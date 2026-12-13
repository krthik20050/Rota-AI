import threading
import time as _time

import numpy as np
from PySide6.QtCore import QObject, Signal

from audio.recording_session import RecordingSession
from utils.log import get_logger

logger = get_logger(__name__)

_SILENCE_RMS = 0.015  # RMS below this = silence (tune if needed)

# ── sounddevice lazy-load ─────────────────────────────────────────────────────
# Pa_Initialize (called inside `import sounddevice`) can hang indefinitely on
# Windows when an audio driver or Bluetooth device is in a bad state.  Loading
# it in a daemon thread keeps startup non-blocking.  The module ref is written
# once the thread succeeds; None means "still loading or permanently failed".
_sd = None
_sd_load_error: str | None = None
_sd_lock = threading.Lock()


def _load_sounddevice() -> None:
    global _sd, _sd_load_error
    try:
        import sounddevice as _mod

        with _sd_lock:
            _sd = _mod
        logger.info("sounddevice_loaded_ok")
    except Exception as exc:
        with _sd_lock:
            _sd_load_error = str(exc)
        logger.warning("sounddevice_import_failed error=%s", exc)


_sd_loader = threading.Thread(target=_load_sounddevice, daemon=True, name="sd-loader")
_sd_loader.start()


def _get_sd():
    """Return the sounddevice module, or None if not yet loaded / failed."""
    with _sd_lock:
        return _sd


# ─────────────────────────────────────────────────────────────────────────────


class AudioRecorder(QObject):
    """Captures mono audio at 16kHz using sounddevice.

    Provides real-time RMS amplitude for UI feedback and audio chunks for transcription.
    """

    audio_level_signal = Signal(float)
    auto_stop_signal = Signal()  # emitted when silence exceeds threshold

    def __init__(self, samplerate=16000, chunk_size=1024):
        super().__init__()
        self.samplerate = samplerate
        self.chunk_size = chunk_size
        self._is_recording = False
        self._stream = None
        self.input_device = None
        self._rms_value = 0.0
        self._active_session: RecordingSession | None = None
        # Silence auto-stop state
        self._auto_stop_s: float = 0.0  # 0 = disabled
        self._silence_start: float = 0.0  # monotonic time silence started
        self._speech_detected: bool = False  # require speech before timing silence
        self._auto_stop_emitted: bool = False

    def set_auto_stop(self, seconds: float) -> None:
        """Enable silence-based auto-stop. seconds=0 disables it."""
        self._auto_stop_s = max(0.0, seconds)

    def _audio_callback(self, indata, _frames, _callback_time, status):
        """Callback function to receive audio data from the stream.

        NEVER raises — every exception is caught and logged so a single bad
        chunk cannot crash or stall the recording stream.
        """
        try:
            if status:
                logger.warning("Audio callback status: %s", status)

            audio_chunk = indata.copy().flatten()
            if self._active_session is not None:
                try:
                    self._active_session.audio_queue.put(audio_chunk)
                except Exception:
                    logger.exception("audio_queue_put_failed")

            if len(audio_chunk) > 0 and self._is_recording:
                rms = float(np.sqrt(np.mean(audio_chunk.astype(np.float32) ** 2)))
                self.audio_level_signal.emit(rms)

                # Auto-stop on silence
                if self._auto_stop_s > 0 and not self._auto_stop_emitted:
                    if rms > _SILENCE_RMS:
                        self._speech_detected = True
                        self._silence_start = 0.0  # reset on speech
                    elif self._speech_detected:
                        now = _time.monotonic()
                        if self._silence_start == 0.0:
                            self._silence_start = now
                        elif now - self._silence_start >= self._auto_stop_s:
                            self._auto_stop_emitted = True
                            self.auto_stop_signal.emit()
                            logger.info("auto_stop_triggered silence_s=%.1f", self._auto_stop_s)
        except Exception:
            logger.exception("audio_callback_error_chunk_dropped")

    @property
    def rms_amplitude(self):
        """Current RMS amplitude for UI animation."""
        return self._rms_value

    @property
    def is_recording(self):
        """Public read-only recording state."""
        return self._is_recording

    def start(self, session: RecordingSession):
        """Starts the audio recording stream."""
        if self._is_recording:
            return

        sd = _get_sd()
        if sd is None:
            with _sd_lock:
                err = _sd_load_error
            if err:
                raise RuntimeError(
                    f"Audio input backend unavailable: {err}. "
                    "Check that a microphone is connected and the audio service is running."
                )
            raise RuntimeError(
                "Audio input is still initializing. Wait a moment and try again. "
                "If this persists, restart the app or check your audio service."
            )

        # Reset silence-detection state for each new recording
        self._silence_start = 0.0
        self._speech_detected = False
        self._auto_stop_emitted = False

        self._is_recording = True
        self._active_session = session
        self._stream = sd.InputStream(
            device=self.input_device or None,
            samplerate=self.samplerate,
            channels=1,
            dtype="float32",
            callback=self._audio_callback,
            blocksize=self.chunk_size,
        )
        self._stream.start()

    def stop(self, session: RecordingSession | None = None):
        """Stops the audio recording stream."""
        if not self._is_recording:
            return

        self._is_recording = False
        # Null out _active_session BEFORE stopping the stream so the audio
        # callback cannot race to call audio_queue.put() on a session that
        # is about to be marked stopped.
        target_session = session or self._active_session
        self._active_session = None
        stream = self._stream
        self._stream = None
        if stream:
            stream.stop()

        if target_session is not None:
            # Signal end-of-audio as soon as the callback stream stops so ProcessorThread
            # begins finalization without waiting on PortAudio stream close.
            target_session.audio_queue.put(None)
            target_session.mark_stopped()

        if stream:
            try:
                stream.close()
            except Exception:
                logger.warning("audio_stream_close_failed", exc_info=True)
        self._rms_value = 0.0

    def get_chunks(self, session: RecordingSession | None = None):
        """Generator that yields audio chunks from the session queue."""
        if session is None:
            session = self._active_session
        if session is None:
            return
        while True:
            chunk = session.audio_queue.get()
            if chunk is None:
                break
            yield chunk
