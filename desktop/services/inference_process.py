"""Reusable, disposable inference process; user-data writes stay in Rota."""

from __future__ import annotations

import logging
import multiprocessing as mp
import threading
import time
from types import SimpleNamespace

logger = logging.getLogger(__name__)


def _serve(connection):
    from ai.ai_processor import AIProcessor
    from audio.transcriber import AudioTranscriber

    transcriber = ai = None
    asr_settings = ai_settings = None
    connection.send("ready")
    try:
        while True:
            request = connection.recv()
            if request is None:
                return
            request_id, operation, settings, payload = request
            try:
                if operation in ("prepare", "asr"):
                    if settings != asr_settings:
                        transcriber = AudioTranscriber(**settings["constructor"])
                        transcriber._groq_api_key = settings["key"]
                        transcriber._use_groq = bool(settings["key"])
                        transcriber._initial_prompt = settings["prompt"]
                        transcriber.denoise_enabled = settings["denoise"]
                        asr_settings = settings
                    if operation == "prepare":
                        # Only setup may fetch weights. Cloud users can start even
                        # if the optional offline fallback is unavailable.
                        try:
                            transcriber.ensure_loaded(allow_download=not settings["key"])
                            local_ready = True
                        except Exception:
                            if not settings["key"]:
                                raise
                            transcriber.warm_vad()
                            local_ready = False
                        if (
                            isinstance(payload, dict)
                            and "constructor" in payload
                            and "keys" in payload
                        ):
                            if payload != ai_settings:
                                ai = AIProcessor(**payload["constructor"])
                                ai._groq_api_key, ai._gemini_api_key = payload["keys"]
                                ai_settings = payload

                        # Warm provider TLS sockets in the background without blocking readiness.
                        def _warm_net(_t=transcriber, _a=ai):
                            try:
                                if _t is not None:
                                    _t.warm_connections()
                                if _a is not None:
                                    _a.warm_connections()
                            except Exception:
                                pass

                        threading.Thread(target=_warm_net, daemon=True, name="net-warmup").start()
                        connection.send((request_id, True, local_ready))
                        continue
                    transcriber._local_files_only = True
                    audio, context = payload
                    result = transcriber._transcribe_with_fallback(audio, context)
                    value = (
                        result,
                        transcriber.consume_backend_event(),
                        transcriber.consume_last_failure_code(),
                    )
                elif operation == "ai":
                    if settings != ai_settings:
                        ai = AIProcessor(**settings["constructor"])
                        ai._groq_api_key, ai._gemini_api_key = settings["keys"]
                        ai_settings = settings
                    text, kwargs, terms, style = payload
                    ai.personal_dict._terms = terms
                    ai._style_profile = SimpleNamespace(
                        to_prompt_injection=lambda value=style: value
                    )
                    result = ai.process_text(text, **kwargs, persist_learning=False)
                    value = (result, ai.last_learnable_result)
                else:
                    raise ValueError("Unknown inference operation")
                connection.send((request_id, True, value))
            except Exception as exc:
                # Never include request contents or keys in IPC error messages.
                connection.send((request_id, False, type(exc).__name__))
    except (EOFError, BrokenPipeError):
        pass
    finally:
        connection.close()


class InferenceProcess:
    """Single-caller transport, owned by ProcessorThread during requests.

    A healthy child retains model/client caches. Cancellation kills only this
    child, never the parent thread that commits recovery checkpoints.
    """

    def __init__(self, *, target=_serve):
        self._target = target
        self._process = self._connection = None
        self._io_thread = None
        self._request_id = 0

    def _exchange(self, request, check_cancelled, deadline, *, send=True):
        # Pipe.send/recv can block on a partial/large frame. Keep BOTH off the
        # owning worker so cancellation can kill the peer and unblock pipe I/O.
        finished = threading.Event()
        outcome = []
        connection = self._connection

        def exchange():
            try:
                if send:
                    connection.send(request)
                outcome.append((True, connection.recv()))
            except Exception as exc:
                outcome.append((False, exc.with_traceback(None)))
            finally:
                finished.set()

        self._io_thread = threading.Thread(target=exchange, daemon=True)
        self._io_thread.start()
        while True:
            check_cancelled()
            if time.monotonic() >= deadline:
                raise TimeoutError("Inference deadline exceeded")
            if finished.wait(0.05):
                self._io_thread.join()
                self._io_thread = None
                check_cancelled()
                success, value = outcome[0]
                if not success:
                    raise value
                return value

    def call(self, operation, settings, payload, check_cancelled, *, timeout=300):
        deadline = time.monotonic() + timeout
        try:
            check_cancelled()
            if self._process is None:
                context = mp.get_context("spawn")
                parent, child = context.Pipe()
                self._connection = parent
                self._process = context.Process(target=self._target, args=(child,), daemon=True)
                try:
                    self._process.start()
                finally:
                    child.close()
                if self._exchange(None, check_cancelled, deadline, send=False) != "ready":
                    raise RuntimeError("Inference process failed to initialize")
            self._request_id += 1
            request_id = self._request_id
            returned_id, success, value = self._exchange(
                (request_id, operation, settings, payload), check_cancelled, deadline
            )
            check_cancelled()
            if returned_id != request_id:
                raise RuntimeError("Stale inference response")
            if not success:
                raise RuntimeError(f"Inference failed ({value})")
            return value
        except BaseException:
            self.close()
            raise

    def close(self):
        process, connection = self._process, self._connection
        if process is not None and process.pid is not None:
            if process.is_alive():
                process.terminate()
            process.join(1)
            if process.is_alive():
                process.kill()
                process.join(1)
            if process.is_alive():
                raise RuntimeError("Inference process could not be stopped")
        if connection is not None:
            connection.close()
        if self._io_thread is not None:
            self._io_thread.join(1)
            if self._io_thread.is_alive():
                raise RuntimeError("Inference pipe could not be closed")
            self._io_thread = None
        if process is not None:
            process.close()
        self._process = self._connection = None

    @staticmethod
    def _speech_settings(transcriber):
        return {
            "constructor": dict(
                model_size=transcriber._model_size,
                speech_language=getattr(transcriber, "speech_language", "en"),
                device=transcriber._device,
                compute_type=transcriber._compute_type,
                cpu_threads=transcriber._cpu_threads,
                transcription_quality=transcriber.transcription_quality,
            ),
            "key": transcriber._groq_api_key,
            "prompt": transcriber._initial_prompt,
            "denoise": getattr(transcriber, "denoise_enabled", False),
        }

    @staticmethod
    def _ai_settings(ai):
        if ai is None:
            return None
        return {
            "constructor": dict(
                writing_mode=ai.writing_mode,
                ai_provider=ai.ai_provider,
                ollama_model=ai.ollama_model,
                ollama_url=ai.ollama_url,
            ),
            "keys": (ai._groq_api_key, ai._gemini_api_key),
        }

    def prepare(self, transcriber, check_cancelled, ai=None):
        return self.call(
            "prepare",
            self._speech_settings(transcriber),
            self._ai_settings(ai),
            check_cancelled,
        )

    def transcribe(self, transcriber, audio, context, check_cancelled):
        settings = self._speech_settings(transcriber)
        result, event, failure = self.call("asr", settings, (audio, context), check_cancelled)
        with transcriber._backend_event_lock:
            transcriber._last_backend_used, transcriber._last_backend_reason = event
            transcriber._last_failure_code = failure
        return result

    def rewrite(self, ai, text, check_cancelled, **kwargs):
        settings = self._ai_settings(ai)
        profile = ai._get_style_profile()
        payload = (text, kwargs, dict(ai.personal_dict._terms), profile.to_prompt_injection())
        # Leave enough time to deliver the transcript before the outer watchdog.
        budget = min(18.0, 5.0 + len(text.split()) / 30)
        result, learnable = self.call("ai", settings, payload, check_cancelled, timeout=budget)
        check_cancelled()
        ai.last_learnable_result = learnable
        logger.info("cleanup_result accepted_model_output=%s", learnable is not None)
        if learnable is not None:
            try:
                ai.personal_dict.learn_from_text(learnable)
            except Exception:
                logger.warning("inference_dictionary_save_failed")
            try:
                profile.save()
            except Exception:
                logger.warning("inference_style_save_failed")
        return result
