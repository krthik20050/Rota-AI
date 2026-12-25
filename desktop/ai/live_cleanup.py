"""One opt-in, speculative cloud cleanup for a completed paragraph per recording."""

import re
from concurrent.futures import ThreadPoolExecutor


class LiveCleanup:
    def __init__(self, ai, provider, context):
        self.ai = ai
        self.provider = provider
        self.context = context
        self.prefix = ""
        self.pending = None
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="live-cleanup")

    def offer(self, text):
        if self.pending is not None or not text.endswith((".", "?", "!")):
            return
        if len(text.split()) < 4 or len(text) > 4000:
            return
        self.prefix = text
        self.pending = self.pool.submit(self._clean, text)

    def _clean(self, text):
        from ai.ai_processor import AIProcessor

        # Never share the recording worker's inference pipe, client or learning state.
        worker = AIProcessor(writing_mode="clean", ai_provider=self.provider)
        worker.update_api_keys(self.ai._groq_api_key, self.ai._gemini_api_key)
        try:
            result = worker.process_text(
                text,
                app_context=self.context,
                field_text="",
                ai_provider=self.provider,
                persist_learning=False,
            )
            return result if worker.last_learnable_result else ""
        finally:
            for client in (worker._gemini_client, worker._groq_client):
                if client is not None:
                    client.close()

    def split(self, raw):
        fallback = ("", raw)
        if not self.pending or not self.pending.done():
            return fallback
        # A continuation may reverse a command or complete a list.
        if raw != self.prefix and (
            len(self.prefix.split()) < 60
            or getattr(self.context, "category", "") == "prompt"
            or not raw.startswith(self.prefix + " ")
        ):
            return fallback
        try:
            result = self.pending.result().strip()
        except Exception:
            return fallback
        if not result or re.findall(r"\d+", result) != re.findall(r"\d+", self.prefix):
            return fallback
        return result, raw[len(self.prefix) :].strip()

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)
