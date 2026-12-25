from __future__ import annotations

import time
import traceback

import numpy as np
from PySide6.QtCore import QThread, Signal

from app.logging_config import log_event, logger

# ── Failure stage codes (exact strings logged & shown toasts) ──────────────
# Shared codes from lower layers — imported so we don't re-define them.
from audio.transcriber import (
    FAIL_GROQ_AUTH,
    FAIL_GROQ_ERROR,
    FAIL_GROQ_RATE_LIMIT,
    FAIL_GROQ_TIMEOUT,
    FAIL_LOCAL_MODEL,
    AudioTranscriber,
)
from audio.vad import FAIL_VAD_NO_SPEECH

# Processor-thread-only codes (not shared with audio layer)
FAIL_CANCELLED = "FAIL_CANCELLED"
FAIL_TIMEOUT = "FAIL_TIMEOUT"
FAIL_UNKNOWN = "FAIL_UNKNOWN"


# ── User-facing messages keyed by failure code ────────────────────────────
FAILURE_MESSAGES: dict[str, str] = {
    FAIL_VAD_NO_SPEECH: "No speech detected — your mic may be off, too quiet, or muted",
    FAIL_GROQ_ERROR: "Groq transcription failed (unknown error). Falling back to local Whisper.",
    FAIL_GROQ_AUTH: "Groq API key is invalid. Go to Settings → API Keys to update it.",
    FAIL_GROQ_RATE_LIMIT: "Groq rate limit reached. Switched to local transcription. Try again in a minute.",
    FAIL_GROQ_TIMEOUT: "Groq timed out. Switched to local transcription — try again.",
    FAIL_LOCAL_MODEL: "Local Whisper model unavailable — restart the app or check Settings → Model",
    FAIL_CANCELLED: "Recording cancelled.",
    FAIL_TIMEOUT: "Transcription timed out — try a shorter recording or a smaller model",
    FAIL_UNKNOWN: "An unexpected error occurred during transcription. Check the log file for details.",
}


class ProcessorThread(QThread):
    """Decode paused phrases during capture, then clean the complete transcript.

    Every failure path emits ``error`` with a human-readable failure_code
    so the UI can show a specific toast instead of a generic message.
    """

    partial = Signal(str, str)
    completed = Signal(str, str, bool, str, float, float, bool, str)
    error = Signal(str, str, str, str)  # (err_msg, correlation_id, traceback, failure_code)

    _SILENCE_PEAK = 1e-6

    def __init__(
        self,
        session,
        transcriber,
        ai_processor=None,
        live_transcription_enabled=True,
        recovery_store=None,
        retry_id=None,
        inference_process=None,
    ):
        super().__init__()
        self.session = session
        self.transcriber = transcriber
        self.ai_processor = ai_processor
        self.recovery_store = recovery_store
        self.retry_id = retry_id
        self.inference_process = inference_process
        self.live_transcription_enabled = live_transcription_enabled
        self.correlation_id = session.id
        # Exposed for debug window memory diagnostic
        self.stream_buffer_samples = 0
        self._total_recording_samples = 0

    @property
    def stream_buffer_memory_mb(self) -> float:
        """Retained capture buffer in MB (float32 = 4 bytes per sample)."""
        return (self.stream_buffer_samples * 4) / (1024.0 * 1024.0)

    def _check_cancelled(self):
        if self.isInterruptionRequested():
            raise RuntimeError("processing cancelled")

    def run(self):
        thread_logger = logger.bind(correlation_id=self.correlation_id)
        processing_start = time.perf_counter()
        log_event("processing_start", correlation_id=self.correlation_id)
        stream = None
        prefix = ""
        early = None
        try:
            audio_chunks: list[np.ndarray] = []

            app_ctx = self.session.app_context
            if app_ctx is None:
                from injection.app_detector import get_active_app

                app_ctx = get_active_app()
            # Keep vocabulary out of stored app context and model cache keys.
            from copy import copy

            speech_context = copy(app_ctx)
            dictionary = getattr(self.ai_processor, "personal_dict", None)
            if dictionary and hasattr(dictionary, "recognition_terms"):
                speech_context.spelling_terms = dictionary.recognition_terms()
                speech_context.cloud_spelling_hints = getattr(
                    self.session, "cloud_spelling_hints", False
                )
            thread_logger.info(
                "processor_active_app",
                app_name=app_ctx.app_name,
                process=app_ctx.process_name,
                tone=app_ctx.tone,
                category=getattr(app_ctx, "category", ""),
            )
            app_category = getattr(app_ctx, "category", "") or ""
            is_prompt = bool(app_category == "prompt")
            # Only digital silence is safe to discard before recognition.
            # Quiet speech must reach ASR and the recovery journal.
            _had_speech = self.retry_id is not None

            recognize_args = {}
            if self.inference_process is not None:
                recognize_args["recognize"] = lambda audio, context: (
                    self.inference_process.transcribe(
                        self.transcriber, audio, context, self._check_cancelled
                    )
                )
            if self.live_transcription_enabled and not self.retry_id:
                from audio.live_segments import LiveSegments

                if (
                    getattr(self.session, "live_cleanup_enabled", False)
                    and self.ai_processor
                    and self.session.writing_mode == "clean"
                    and app_category != "terminal"
                    and self.ai_processor._backend_for(self.session.ai_provider)
                    in {"groq", "gemini"}
                ):
                    from ai.live_cleanup import LiveCleanup

                    early = LiveCleanup(self.ai_processor, self.session.ai_provider, app_ctx)

                def on_progress(partial_text):
                    self.partial.emit(partial_text, str(self.correlation_id or ""))
                    if early and not self.session.stop_event.is_set():
                        early.offer(partial_text)

                stream = LiveSegments(
                    lambda audio: self.transcriber.transcribe_array_with_backend(
                        audio, app_context=speech_context, **recognize_args
                    ),
                    self._check_cancelled,
                    thread_logger,
                    on_progress=on_progress,
                )

            for chunk in () if self.retry_id else self.session.iter_chunks():
                self._check_cancelled()
                audio_chunks.append(chunk)
                self._total_recording_samples += len(chunk)
                self.stream_buffer_samples = self._total_recording_samples
                peak = float(np.max(np.abs(chunk))) if len(chunk) else 0.0
                if peak > self._SILENCE_PEAK:
                    _had_speech = True
                if stream and not self.session.stop_event.is_set():
                    stream.feed(audio_chunks, self._total_recording_samples)

            self._check_cancelled()
            # Capture time is not ASR latency. Start only once the stop sentinel
            # has been consumed, including concatenation in the processing cost.
            transcription_start = time.perf_counter()
            # Skip model work only when every captured chunk is digital silence.
            if not _had_speech:
                transcription_seconds = time.perf_counter() - transcription_start
                log_event(
                    "transcription_end",
                    duration_ms=transcription_seconds * 1000.0,
                    has_text=False,
                    correlation_id=self.correlation_id,
                    reason="no_speech_detected",
                )
                self.completed.emit(
                    "",
                    "",
                    False,
                    str(self.correlation_id or ""),
                    float(transcription_seconds or 0.0),
                    0.0,
                    False,
                    "",
                )
                return

            if self.retry_id:
                full_audio, _, progress = self.recovery_store.load(self.retry_id)
                self.session.recovery_id = self.retry_id
                self.session.recovery_saved = True
            else:
                full_audio = np.concatenate(audio_chunks).astype(np.float32, copy=False)
                progress = None
                if self.recovery_store is not None:
                    self.session.recovery_id = self.session.id
                    metadata = {
                        "app_context": {
                            key: getattr(app_ctx, key, "")
                            for key in ("app_name", "process_name", "tone", "category")
                        },
                        "field_text": getattr(self.session, "field_text", ""),
                        "writing_mode": getattr(self.session, "writing_mode", None),
                        "ai_provider": getattr(self.session, "ai_provider", None),
                        "ai_enabled": self.ai_processor is not None,
                        "duration_seconds": len(full_audio) / 16000,
                    }
                    progress = self.recovery_store.create(self.session.id, full_audio, metadata)
                    self.session.recovery_saved = True
            audio_chunks.clear()

            def checkpoint(candidate):
                self._check_cancelled()
                self.recovery_store.checkpoint(self.session.recovery_id, candidate)
                self.session.raw_text = " ".join(candidate["texts"])

            # Save full audio before waiting on any in-flight provider. Only
            # advance the recovery cursor after a successful phrase.
            if stream:
                stream.collect()
                if stream.progress["next_sample"]:
                    if progress is not None:
                        checkpoint(stream.progress)
                    progress = stream.progress
            recovery_args = dict(recognize_args)
            if progress is not None:
                recovery_args["progress"] = progress
                if self.recovery_store is not None:
                    recovery_args["checkpoint"] = checkpoint
            raw_text, backend_used = self.transcriber.transcribe_array_with_backend(
                full_audio, app_context=speech_context, **recovery_args
            )
            raw_text = (raw_text or "").strip()
            del full_audio
            self.stream_buffer_samples = 0
            self._check_cancelled()

            transcription_seconds = time.perf_counter() - transcription_start
            self.session.raw_text = raw_text
            log_event(
                "transcription_end",
                duration_ms=transcription_seconds * 1000.0,
                has_text=bool(raw_text.strip()),
                correlation_id=self.correlation_id,
            )

            if not raw_text:
                if self.recovery_store is not None and self.session.recovery_saved:
                    self.recovery_store.complete(self.session.recovery_id, "")
                self.completed.emit(
                    "",
                    "",
                    False,
                    str(self.correlation_id or ""),
                    float(transcription_seconds or 0.0),
                    0.0,
                    False,
                    "",
                )
                return

            # Prompt editors use the configured mode but keep existing chat private.
            ai_start = time.perf_counter()
            ai_failed = False
            if self.ai_processor is not None:
                try:
                    rewrite = self.ai_processor.process_text
                    if self.inference_process is not None:

                        def rewrite(text, **kwargs):
                            return self.inference_process.rewrite(
                                self.ai_processor, text, self._check_cancelled, **kwargs
                            )

                    prefix, remaining = early.split(raw_text) if early else ("", raw_text)
                    if early:
                        thread_logger.info(
                            "early_cleanup_result", reused=bool(prefix), complete=not remaining
                        )
                    tail = (
                        rewrite(
                            remaining,
                            correlation_id=self.correlation_id,
                            app_context=app_ctx,
                            field_text="" if is_prompt else getattr(self.session, "field_text", ""),
                            writing_mode=getattr(self.session, "writing_mode", None),
                            ai_provider=getattr(self.session, "ai_provider", None),
                        )
                        if remaining
                        else ""
                    )
                    if remaining and not tail:
                        tail = remaining
                    cleaned_text = "\n\n".join(part for part in (prefix, tail) if part)
                    self.session.ai_cleaned = bool(prefix) or isinstance(
                        getattr(self.ai_processor, "last_learnable_result", None), str
                    )
                except Exception:
                    self._check_cancelled()
                    thread_logger.warning("ai_cleanup_failed_using_local", exc_info=True)
                    cleaned_text = raw_text
                    if (
                        getattr(self.session, "writing_mode", None) == "clean"
                        and app_category != "terminal"
                    ):
                        from ai.text_utils import (
                            _rule_based_clean,
                            format_dictation,
                        )

                        cleaned_text = (
                            format_dictation(_rule_based_clean(raw_text), app_category) or raw_text
                        )
                    ai_failed = True
            else:
                cleaned_text = raw_text
            ai_seconds = time.perf_counter() - ai_start
            self._check_cancelled()
            if prefix and not ai_failed and dictionary:
                # Only reused early output bypassed the normal rewrite learner.
                dictionary.learn_from_text(prefix)
            self.session.cleaned_text = cleaned_text
            if self.recovery_store is not None and getattr(self.session, "recovery_saved", False):
                self.recovery_store.complete(self.session.recovery_id, cleaned_text)

            log_event(
                "processing_success",
                duration_ms=(time.perf_counter() - processing_start) * 1000.0,
                correlation_id=self.correlation_id,
                is_prompt=is_prompt,
            )
            self.completed.emit(
                str(raw_text or ""),
                str(cleaned_text or ""),
                bool(is_prompt),
                str(self.correlation_id or ""),
                float(transcription_seconds or 0.0),
                float(ai_seconds or 0.0),
                bool(ai_failed),
                str(backend_used or ""),
            )
        except Exception as exc:
            tb = traceback.format_exc()
            err_text = str(exc)
            failure_code = FAIL_UNKNOWN
            if "cancelled" in err_text.lower():
                failure_code = FAIL_CANCELLED
            elif isinstance(exc, TimeoutError):
                failure_code = FAIL_TIMEOUT
            thread_logger.error(
                "processing_failed",
                failure_code=failure_code,
                exc_info=True,
            )
            log_event(
                "processing_failed",
                status="failed",
                failure_code=failure_code,
                duration_ms=(time.perf_counter() - processing_start) * 1000.0,
                correlation_id=self.correlation_id,
                error=err_text,
            )
            self.error.emit(
                str(err_text),
                str(self.correlation_id or ""),
                str(tb or ""),
                str(failure_code),
            )

        finally:
            if early:
                early.close()
            if stream:
                stream.close()
            self.stream_buffer_samples = 0


class TranscriberLoadThread(QThread):
    loaded = Signal(object, str, str, float)
    error = Signal(str, str)

    def __init__(
        self,
        model_size,
        cpu_threads=0,
        transcription_quality="balanced",
        speech_language="en",
        inference_process=None,
        ai_processor=None,
    ):
        super().__init__()
        self.inference_process = inference_process
        self.ai_processor = ai_processor
        self.speech_language = speech_language
        self.model_size = model_size
        self.cpu_threads = cpu_threads
        self.transcription_quality = transcription_quality

    def _prepare(self, transcriber):
        if self.inference_process is None:
            return

        def check_cancelled():
            if self.isInterruptionRequested():
                raise RuntimeError("Model preparation cancelled")

        transcriber.local_ready = self.inference_process.prepare(
            transcriber, check_cancelled, ai=self.ai_processor
        )

    def run(self):
        try:
            load_start = time.perf_counter()
            try:
                transcriber = AudioTranscriber(
                    model_size=self.model_size,
                    cpu_threads=self.cpu_threads,
                    transcription_quality=self.transcription_quality,
                    speech_language=self.speech_language,
                )
                self._prepare(transcriber)
                self.loaded.emit(
                    transcriber, self.model_size, self.model_size, time.perf_counter() - load_start
                )
            except RuntimeError as exc:
                if "mkl_malloc" in str(exc).lower() and self.model_size != "base":
                    logger.warning("mkl_malloc_fallback", model_size=self.model_size)
                    # Fallback to base model if large model fails
                    transcriber = AudioTranscriber(
                        model_size="base",
                        cpu_threads=self.cpu_threads,
                        transcription_quality=self.transcription_quality,
                        speech_language=self.speech_language,
                    )
                    self._prepare(transcriber)
                    self.loaded.emit(
                        transcriber, self.model_size, "base", time.perf_counter() - load_start
                    )
                else:
                    raise
        except Exception as exc:
            logger.error("transcriber_load_failed", model_size=self.model_size, exc_info=True)
            self.error.emit(self.model_size, str(exc))
