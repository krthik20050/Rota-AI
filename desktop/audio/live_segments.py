"""Decode completed phrases during capture, leaving only the final tail for stop."""

from concurrent.futures import ThreadPoolExecutor

import numpy as np


class LiveSegments:
    """Streams pause-delimited speech phrases to ASR while recording continues."""

    # Minimum audio before attempting a phrase cut (1.5s at 16 kHz)
    _MIN_PHRASE_SAMPLES = 24000
    # Keep short list items together through comma-length pauses (5 x 64 ms).
    _PAUSE_QUIET_SAMPLES = 5120
    # Continuous monologue fallback cut (10.0s at 16 kHz) on a breath/energy dip
    _MAX_CONTINUOUS_SAMPLES = 160000

    def __init__(self, recognize, check_cancelled, logger, on_progress=None):
        self.recognize = recognize
        self.check_cancelled = check_cancelled
        self.logger = logger
        self.on_progress = on_progress
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="phrase")
        self.pending = None
        self.progress = {"next_sample": 0, "texts": [], "backends": []}
        self.start = 0
        self.end = 0
        self.noise_floor = 0.004
        self.speech_rms = 0.0
        self.has_speech = False
        self.quiet = 0
        self.disabled = False

    def feed(self, chunks, total):
        if self.disabled:
            return
        chunk = chunks[-1]
        if not len(chunk):
            return

        rms = float(np.sqrt(np.mean(np.square(chunk))))
        # Adapt to ambient mic noise instead of assuming near-digital zero during pauses.
        speech_thresh = max(0.008, self.noise_floor * 2.5)
        quiet_thresh = max(self.noise_floor * 1.8, min(0.015, self.speech_rms * 0.28))

        if rms > speech_thresh:
            self.has_speech = True
            self.speech_rms = max(self.speech_rms * 0.995, rms)
            self.quiet = 0
        elif rms <= quiet_thresh:
            self.quiet += len(chunk)
            # Gently track ambient noise floor when not actively speaking.
            self.noise_floor = min(0.025, max(0.001, self.noise_floor * 0.92 + rms * 0.08))
        else:
            self.speech_rms *= 0.995
            self.quiet = 0

        if self.pending is not None:
            if not self.pending.done():
                return
            self.collect()
            if self.disabled:
                return

        if not self.has_speech:
            return

        span = total - self.progress["next_sample"]
        pause_ready = span >= self._MIN_PHRASE_SAMPLES and self.quiet >= self._PAUSE_QUIET_SAMPLES
        # For continuous 10s+ monologues without a full pause, cut only on a genuine
        # low-energy breath dip (never on steady synthetic signals).
        monologue_dip = (
            span >= self._MAX_CONTINUOUS_SAMPLES
            and self.speech_rms > 0.0
            and rms <= max(self.noise_floor * 2.2, self.speech_rms * 0.40)
        )
        if not (pause_ready or monologue_dip):
            return

        audio = np.concatenate(chunks[self.start :]).astype(np.float32, copy=False)
        self.start = len(chunks)
        self.quiet = 0
        self.speech_rms = 0.0
        self.has_speech = False
        self.end = total
        self.logger.info("stream_started", through_sample=total)
        self.pending = self.pool.submit(self.recognize, audio)

    def collect(self):
        if self.pending is None:
            return
        future, self.pending = self.pending, None
        try:
            text, backend = future.result()
        except Exception:
            self.check_cancelled()
            self.logger.warning("stream_retry_at_stop")
            self.disabled = True
            return
        self.check_cancelled()
        cleaned = (text or "").strip()
        if backend == "silence":
            # Silero VAD confirmed this prefix segment had no speech; skip it without disabling.
            self.progress["next_sample"] = self.end
            return
        if not cleaned:
            # No confident phrase. Reconsider with the following speech.
            self.disabled = True
            return
        self.progress["texts"].append(cleaned)
        self.progress["next_sample"] = self.end
        self.progress["backends"] = sorted(
            set(self.progress["backends"]).union(backend.split("+")) - {""}
        )
        self.logger.info("stream_recognized", through_sample=self.end)
        if self.on_progress is not None:
            try:
                self.on_progress(" ".join(self.progress["texts"]))
            except Exception:
                pass

    def close(self):
        self.pool.shutdown(wait=True, cancel_futures=True)
