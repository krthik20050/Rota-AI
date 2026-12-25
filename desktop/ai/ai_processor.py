"""
WisprFlow-grade AI text processor for Rota AI.

Architecture:
  Raw Whisper transcript
    → Spoken punctuation pre-processing
    → Dynamic context-aware LLM cleanup (Gemini primary, Groq fallback)
    → Auto-learning personal dictionary extraction
    → Final polished intent-based text

Key design decisions:
  - Gemini is the PRIMARY cleanup engine (generous rate limits, excellent formatting)
  - Groq is the FALLBACK (ultra-fast but rate-limited)
  - Prompts are dynamically constructed per-dictation with app context + tone
  - Personal dictionary auto-grows from every processed text
"""

import json
import os
import re
import threading
import time as _time
import urllib.error
import urllib.request

import httpx
import structlog
from groq import Groq

from ai.personal_dictionary import PersonalDictionary
from ai.prompts import _AUTO_STRUCTURE_PROMPT, _COMMAND_PATTERNS, should_run_structure_pass
from ai.rate_limiter import (
    _INJECTION_PATTERNS,
    _MAX_PERSONAL_TERMS,
    _MAX_SYSTEM_PROMPT_LENGTH,
    _MAX_TRANSCRIPT_LENGTH,
    _gemini_rate_limiter,
    _groq_rate_limiter,
)
from ai.style_profile import StyleProfile
from ai.text_utils import (
    _build_dynamic_prompt,
    _is_too_different,
    _preprocess_spoken_punctuation,
    _rule_based_clean,
    _sanitize_llm_output,
    format_dictation,
)

_DEFAULT_URLOPEN = urllib.request.urlopen

logger = structlog.get_logger(__name__)

WRITING_MODES = {"raw", "clean", "professional", "casual", "bullets", "email", "summarize"}


# ---------------------------------------------------------------------------
# Main AI Processor
# ---------------------------------------------------------------------------


class AIProcessor:
    """
    WisprFlow-grade semantic voice dictation processor with context awareness.

    Architecture:
      - Primary: Gemini 2.0 Flash Lite (generous rate limits, excellent at formatting)
      - Fallback 1: Groq Llama 3.3 70B versatile (ultra-fast)
      - Fallback 2: Groq Llama 3.1 8B instant (fast, lower quality)
      - Fallback 3: Rule-based regex cleanup (always available, no API)
    """

    def __init__(
        self,
        writing_mode: str = "clean",
        ai_provider: str = "gemini",
        ollama_model: str = "llama3.2:1b",
        ollama_url: str = "http://localhost:11434",
        **kwargs,
    ):
        if writing_mode not in WRITING_MODES:
            logger.warning("unknown_writing_mode", mode=writing_mode, fallback="clean")
            writing_mode = "clean"

        self.writing_mode = writing_mode
        self.ai_provider = ai_provider
        self.ollama_model = ollama_model
        self.ollama_url = ollama_url.rstrip("/")
        self.last_error = False

        # Load API keys from environment
        self._groq_api_key = os.environ.get("GROQ_API_KEY", "")
        self._gemini_api_key = os.environ.get("GEMINI_API_KEY", "")
        self._groq_client = None  # Lazy-initialized, cached
        self._gemini_client: httpx.Client | None = None  # Persistent keep-alive pool for Gemini
        self._client_lock = threading.Lock()

        self._cooldowns: dict[str, float] = {}  # model_id → monotonic ts when cooldown expires

        # Auto-learning personal dictionary
        self.personal_dict = PersonalDictionary()

        # Cached StyleProfile — loaded once on first use (lazy), saved
        # after each AI call if dirty (the auto-improvement system calls
        # learn_from_correction directly on the cached instance).
        self._style_profile: StyleProfile | None = None

    def update_api_keys(self, groq_key: str = "", gemini_key: str = "") -> None:
        """Update API keys at runtime (e.g. after onboarding saves new keys)."""
        if groq_key:
            self._groq_api_key = groq_key
            self._groq_client = None  # Invalidate cached client
        if gemini_key:
            self._gemini_api_key = gemini_key
            if self._gemini_client is not None:
                try:
                    self._gemini_client.close()
                except Exception:
                    pass
                self._gemini_client = None

    @property
    def is_configured(self) -> bool:
        return True

    @property
    def active_backend(self) -> str:
        return self._backend_for(self.ai_provider)

    def _backend_for(self, provider: str) -> str:
        if provider == "gemini" and self._gemini_api_key:
            return "gemini"
        elif provider == "groq" and self._groq_api_key:
            return "groq"
        elif provider == "ollama":
            return "ollama"
        if provider == "auto":
            if self._groq_api_key:
                return "groq"
            if self._gemini_api_key:
                return "gemini"
        return "rule-based"

    @property
    def model(self) -> str:
        backend = self.active_backend
        if backend == "gemini":
            return (
                "gemini-flash-lite-latest" if self.ai_provider == "auto" else "gemini-flash-latest"
            )
        elif backend == "groq":
            return (
                "openai/gpt-oss-20b"
                if self._in_cooldown("qwen/qwen3.8-27b")
                else "qwen/qwen3.8-27b"
            )
        elif backend == "ollama":
            return self.ollama_model
        return "rule-based"

    def should_generate_prompt(self, text):
        return False, None

    def detect_command(self, text: str) -> tuple[str, str]:
        """
        Check if the transcribed text begins with a voice command phrase.
        Returns (command_mode, content_text) or ("", original_text).
        """
        sample = text[:120]
        for pattern, mode in _COMMAND_PATTERNS:
            m = pattern.search(sample)
            if m:
                remaining = text[: m.start()] + text[m.end() :]
                remaining = re.sub(r"^[\s,.\-–—]+", "", remaining).strip()
                if remaining:
                    logger.debug("command_detected", mode=mode, content_preview=remaining[:40])
                    return mode, remaining
        return "", text

    def process_text(
        self,
        text: str,
        correlation_id=None,
        writing_mode: str = None,
        app_context=None,
        field_text: str = "",
        ai_provider: str | None = None,
        persist_learning: bool = True,
    ) -> str:
        """
        Clean and transform transcribed text using the configured AI backend.

        Args:
            text: raw transcription from Whisper
            correlation_id: for log tracing
            writing_mode: override instance writing_mode for this call
            app_context: AppContext from field_detector — informs formatting
            ai_provider: session provider override, without changing shared defaults
            field_text: existing text in the input field for continuity
        """
        self.last_learnable_result = None
        text = (text or "").strip()
        if not text:
            return ""

        mode = writing_mode if writing_mode and writing_mode in WRITING_MODES else self.writing_mode

        if mode == "raw":
            return text

        format_prose = mode == "clean" and getattr(app_context, "category", "") != "terminal"

        def fallback():
            cleaned = _rule_based_clean(text)
            return (
                format_dictation(cleaned, getattr(app_context, "category", "other"))
                if format_prose
                else cleaned
            )

        # SECURITY: Reject overly long inputs
        if len(text) > _MAX_TRANSCRIPT_LENGTH:
            logger.warning("transcript_too_long", length=len(text), cid=correlation_id)
            return fallback()

        # SECURITY: Check for prompt injection patterns
        for pattern in _INJECTION_PATTERNS:
            if pattern.search(text):
                logger.warning(
                    "prompt_injection_detected", cid=correlation_id, pattern=pattern.pattern[:40]
                )
                return fallback()

        # SECURITY: Strip triple-quote sequences that could break prompt structure
        text = text.replace('"""', '" " "').replace("'''", "' ' '")

        # Pre-process spoken punctuation before LLM call
        text = _preprocess_spoken_punctuation(text)

        provider = ai_provider if ai_provider is not None else self.ai_provider
        backend = self._backend_for(provider)
        if backend == "rule-based":
            return fallback()

        # Build context-aware dynamic prompt with style preferences
        personal_terms = self.personal_dict.get_terms()[:_MAX_PERSONAL_TERMS]  # SECURITY: cap terms
        style_profile = self._get_style_profile()
        system_prompt = _build_dynamic_prompt(
            writing_mode=mode,
            app_context=app_context,
            field_text=field_text,
            personal_terms=personal_terms if personal_terms else None,
            style_preferences=style_profile.to_prompt_injection(),
            compact=mode == "clean"
            and len(text) <= 160
            and not re.search(
                r"[,;:\n•]|\b(?:first|second|steps|list|buy|pack|items|things|tasks|then|number)\b",
                text,
                re.I,
            ),
        )

        if format_prose and len(text.split()) >= 80:
            system_prompt = (
                "For this long dictation, separate topics and requests with blank lines. "
                "Use short paragraphs of two to four related sentences. Keep the speaker's "
                "wording and every detail. Do not summarize. Preserve lists and follow-up questions.\n"
                + system_prompt
            )

        # SECURITY: Cap system prompt length
        if len(system_prompt) > _MAX_SYSTEM_PROMPT_LENGTH:
            system_prompt = system_prompt[:_MAX_SYSTEM_PROMPT_LENGTH]

        # Try primary backend, then cascade through fallbacks
        result = None
        wrapped_text = f'RAW TRANSCRIPT TO CLEAN:\n"""\n{text}\n"""'

        if backend == "ollama":
            result = self._ollama_process(wrapped_text, system_prompt, mode, correlation_id)
        else:
            result = self._cloud_cascade(
                wrapped_text, system_prompt, mode, correlation_id, ai_provider=provider
            )

        if result is not None:
            # Safety net: strip any code blocks / markdown the LLM may have generated
            try:
                result = _sanitize_llm_output(result, text)
            except Exception:
                logger.error("sanitize_llm_output_failed", cid=correlation_id, exc_info=True)
                return fallback()

            try:
                if not result.strip() or (mode == "clean" and _is_too_different(result, text)):
                    logger.warning("ai_cleanup_too_different", cid=correlation_id)
                    return fallback()
            except Exception:
                logger.error(
                    "ai_cleanup_too_different_check_failed", cid=correlation_id, exc_info=True
                )
                return fallback()

            # Resolve unambiguous enumerations locally before paying for another request.
            if format_prose:
                result = format_dictation(result, getattr(app_context, "category", "other"))
            if format_prose and should_run_structure_pass(result):
                try:
                    structured = self._run_structure_pass(
                        result, correlation_id, ai_provider=provider
                    )
                    if structured and not _is_too_different(structured, text):
                        result = format_dictation(
                            structured, getattr(app_context, "category", "other")
                        )
                except Exception:
                    logger.error("structure_pass_failed", cid=correlation_id, exc_info=True)

            self.last_learnable_result = result
            if not persist_learning:
                return result
            # Auto-learn from the polished output
            try:
                self.personal_dict.learn_from_text(result)
            except Exception:
                logger.error("personal_dict_learn_failed", cid=correlation_id, exc_info=True)

            # Save style profile (will be overwritten atomically)
            try:
                style_profile.save()
            except Exception:
                pass

            return result

        # Final fallback: rule-based clean
        return fallback()

    # ------------------------------------------------------------------
    # Cached StyleProfile — avoids disk I/O on every dictation
    # ------------------------------------------------------------------

    def _get_style_profile(self) -> StyleProfile:
        """
        Return the cached StyleProfile, loading from disk on first use.

        Once loaded, the profile stays in memory. The auto-improvement
        system calls learn_from_correction() directly on this cached
        instance, and save() only writes to disk when the dirty flag
        is set — so no periodic reload is needed.
        """
        if self._style_profile is None:
            self._style_profile = StyleProfile.load()
        return self._style_profile

    # ------------------------------------------------------------------
    # AI Auto-Edit: second structural pass (Wispr Flow two-pass architecture)
    # ------------------------------------------------------------------

    def _run_structure_pass(
        self, text: str, correlation_id, ai_provider: str | None = None
    ) -> str | None:
        """
        Run the structural second pass on already-cleaned text.
        Only converts unstructured content to lists/paragraphs — never rephrases.
        Uses the same preferred provider and failure-only fallback policy.
        """
        wrapped = f'TEXT TO STRUCTURE:\n"""\n{text}\n"""'
        provider = ai_provider if ai_provider is not None else self.ai_provider
        if provider == "ollama":
            result = self._ollama_process(wrapped, _AUTO_STRUCTURE_PROMPT, "clean", correlation_id)
        else:
            result = self._cloud_cascade(
                wrapped, _AUTO_STRUCTURE_PROMPT, "clean", correlation_id, ai_provider=provider
            )
        if result:
            try:
                result = _sanitize_llm_output(result, text)
            except Exception:
                logger.error("structure_pass_sanitize_failed", cid=correlation_id, exc_info=True)
                return None
            try:
                if not _is_too_different(result, text):
                    logger.debug("structure_pass_ok", cid=correlation_id)
                    return result
            except Exception:
                logger.error(
                    "structure_pass_too_different_check_failed", cid=correlation_id, exc_info=True
                )
                return result
            logger.warning("structure_pass_too_different", cid=correlation_id)
        return None

    # ------------------------------------------------------------------
    # Gemini REST integration (persistent keep-alive HTTP client)
    # ------------------------------------------------------------------

    def _get_gemini_client(self) -> httpx.Client:
        """Return a cached keep-alive httpx.Client for Gemini REST calls."""
        with self._client_lock:
            if self._gemini_client is None:
                self._gemini_client = httpx.Client(
                    timeout=httpx.Timeout(6.0, connect=2.5),
                    limits=httpx.Limits(max_connections=4, max_keepalive_connections=2),
                )
            return self._gemini_client

    def warm_connections(self) -> None:
        """Preload local profile/dictionary and open TLS connections to configured providers."""
        try:
            self._get_style_profile()
        except Exception:
            pass
        if self._groq_api_key:
            try:
                client = self._get_groq_client()
                # Lightweight GET warms TCP+TLS connection pool without spending completion tokens.
                client.get("/openai/v1/models", cast_to=object, options={"timeout": 2.5})
            except Exception:
                pass
        if self._gemini_api_key:
            try:
                self._get_gemini_client().get(
                    "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1",
                    headers={"x-goog-api-key": self._gemini_api_key},
                    timeout=2.5,
                )
            except Exception:
                pass

    def _gemini_call(
        self,
        model_name: str,
        text: str,
        system_prompt: str,
        correlation_id,
        _acquire_rl: bool = True,
    ) -> str | None:
        """Call one specific Gemini model. Marks 60s cooldown on 429.

        Pass _acquire_rl=False when the caller (_cloud_cascade) has already
        acquired a rate-limit token for the entire Gemini provider group so we
        don't burn multiple tokens per cascade for the same provider.
        """
        if not self._gemini_api_key:
            return None
        if _acquire_rl:
            allowed, retry_after = _gemini_rate_limiter.acquire()
            if not allowed:
                logger.warning(
                    "gemini_rate_limited", retry_after_s=round(retry_after, 1), cid=correlation_id
                )
                return None
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
        )
        body_dict = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": text}]}],
            "generationConfig": {"temperature": 0.1, "maxOutputTokens": 2048},
        }
        try:
            # Keep compatibility when tests monkeypatch urllib.request.urlopen directly.
            if urllib.request.urlopen is not _DEFAULT_URLOPEN:
                req = urllib.request.Request(
                    url,
                    data=json.dumps(body_dict).encode("utf-8"),
                    headers={
                        "Content-Type": "application/json",
                        "x-goog-api-key": self._gemini_api_key,
                    },
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=6) as resp:  # nosec B310: URL is hardcoded to generativelanguage.googleapis.com
                    body = json.loads(resp.read().decode("utf-8"))
            else:
                resp = self._get_gemini_client().post(
                    url,
                    json=body_dict,
                    headers={"x-goog-api-key": self._gemini_api_key},
                )
                if resp.status_code == 429:
                    self._mark_cooldown(model_name)
                    logger.warning("gemini_429_cooldown", model=model_name, cid=correlation_id)
                    return None
                if resp.status_code == 404:
                    self._mark_cooldown(model_name, seconds=3600)
                    logger.error(
                        "gemini_model_unavailable", code=404, model=model_name, cid=correlation_id
                    )
                    return None
                if resp.status_code >= 400:
                    logger.error(
                        "gemini_http_error",
                        code=resp.status_code,
                        model=model_name,
                        cid=correlation_id,
                    )
                    return None
                body = resp.json()
            candidates = body.get("candidates", [])
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                if parts:
                    cleaned = parts[0].get("text", "").strip()
                    if cleaned:
                        logger.debug("gemini_ok", model=model_name, cid=correlation_id)
                        return cleaned
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                self._mark_cooldown(model_name)
                logger.warning("gemini_429_cooldown", model=model_name, cid=correlation_id)
            elif exc.code == 404:
                self._mark_cooldown(model_name, seconds=3600)
                logger.error(
                    "gemini_model_unavailable",
                    code=404,
                    model=model_name,
                    cid=correlation_id,
                )
            else:
                logger.error(
                    "gemini_http_error", code=exc.code, model=model_name, cid=correlation_id
                )
        except Exception as exc:
            logger.error("gemini_failed", model=model_name, error=str(exc), cid=correlation_id)
        return None

    # ------------------------------------------------------------------
    # Groq integration (FALLBACK — ultra-fast but rate-limited)
    # ------------------------------------------------------------------

    def _get_groq_client(self) -> "Groq":
        """Return a cached Groq client, re-creating if the API key changed."""
        with self._client_lock:
            if self._groq_client is None:
                self._groq_client = Groq(api_key=self._groq_api_key, max_retries=0)
            return self._groq_client

    # ------------------------------------------------------------------
    # Preferred-model fallback helpers
    # ------------------------------------------------------------------

    def _in_cooldown(self, model_id: str) -> bool:
        return _time.monotonic() < self._cooldowns.get(model_id, 0.0)

    def _mark_cooldown(self, model_id: str, seconds: float = 60.0) -> None:
        self._cooldowns[model_id] = _time.monotonic() + seconds
        logger.info("model_cooldown_set", model=model_id, cooldown_seconds=int(seconds))

    def _cloud_cascade(
        self,
        wrapped_text: str,
        system_prompt: str,
        mode: str,
        correlation_id,
        ai_provider: str | None = None,
    ) -> str | None:
        """Keep a stable primary; try at most two available models on failure.

        Cooldown and quota skips do not spend an attempt. Request timeouts bound
        each attempt; this is not a hard wall-clock deadline for the whole pipeline.
        """
        # Gemini slots use Google's *stable aliases* (gemini-*-latest), which
        # always point at the current flash/lite/pro generations. Pinning
        # dated names (gemini-2.x-*) rots as Google deprecates models — keys
        # created after a deprecation get hard 404s, which cost ~6s of
        # guaranteed-failing requests per dictation before the Groq fallback.
        # Order: fastest first, most-capable last.
        gemini_slots = (
            [
                ("gemini", "gemini-flash-latest"),
                ("gemini", "gemini-flash-lite-latest"),
            ]
            if self._gemini_api_key
            else []
        )
        groq_slots = (
            [("groq", "qwen/qwen3.8-27b"), ("groq", "openai/gpt-oss-20b")]
            if self._groq_api_key
            else []
        )

        # Successful calls always return to the preferred primary next session.
        provider_preference = ai_provider if ai_provider is not None else self.ai_provider
        if provider_preference == "auto":
            slots = groq_slots[:1] + gemini_slots[::-1] + groq_slots[1:]
        elif provider_preference == "groq":
            slots = groq_slots[:1] + gemini_slots + groq_slots[1:]
        else:
            slots = gemini_slots[:1] + groq_slots + gemini_slots[1:]

        if not slots:
            return None

        attempts = 0

        # Acquire one rate-limit token per provider for the entire cascade so
        # trying multiple models of the same provider doesn't burn N tokens.
        gemini_rl_ok: bool | None = None  # None = not yet checked
        groq_rl_ok: bool | None = None

        for provider, model_id in slots:
            if attempts >= 2:
                break
            if self._in_cooldown(model_id):
                logger.debug("cloud_skip_cooldown", model=model_id, cid=correlation_id)
                continue

            result = None
            if provider == "gemini":
                if gemini_rl_ok is None:
                    allowed, retry_after = _gemini_rate_limiter.acquire()
                    gemini_rl_ok = allowed
                    if not allowed:
                        logger.warning(
                            "gemini_rate_limited_cascade",
                            retry_after_s=round(retry_after, 1),
                            cid=correlation_id,
                        )
                if gemini_rl_ok:
                    attempts += 1
                    result = self._gemini_call(
                        model_id, wrapped_text, system_prompt, correlation_id, _acquire_rl=False
                    )
            elif provider == "groq":
                if groq_rl_ok is None:
                    allowed, retry_after = _groq_rate_limiter.acquire()
                    groq_rl_ok = allowed
                    if not allowed:
                        logger.warning(
                            "groq_rate_limited_cascade",
                            retry_after_s=round(retry_after, 1),
                            cid=correlation_id,
                        )
                if groq_rl_ok:
                    attempts += 1
                    result = self._groq_call(
                        model_id, wrapped_text, system_prompt, correlation_id, _acquire_rl=False
                    )

            if result is not None:
                return result

        logger.warning("cloud_cascade_all_unavailable", cid=correlation_id)
        return None

    def _groq_call(
        self,
        model_name: str,
        text: str,
        system_prompt: str,
        correlation_id,
        _acquire_rl: bool = True,
    ) -> str | None:
        """Call one specific Groq model. Marks 60s cooldown on rate-limit errors."""
        if not self._groq_api_key:
            return None
        if _acquire_rl:
            allowed, retry_after = _groq_rate_limiter.acquire()
            if not allowed:
                logger.warning(
                    "groq_rate_limited", retry_after_s=round(retry_after, 1), cid=correlation_id
                )
                return None
        try:
            client = self._get_groq_client()
            create_kwargs = dict(
                model=model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": text},
                ],
                temperature=0.1,
                max_tokens=2048,
                timeout=3 if len(text) < 600 else 6,
            )
            if "qwen" in model_name:
                create_kwargs["reasoning_effort"] = "none"
            elif "gpt-oss" in model_name:
                create_kwargs["reasoning_effort"] = "low"
            response = client.chat.completions.create(**create_kwargs)
            cleaned = response.choices[0].message.content.strip()
            if cleaned:
                logger.debug("groq_ok", model=model_name, cid=correlation_id)
                return cleaned
            return None
        except Exception as exc:
            err_str = str(exc).lower()
            if getattr(exc, "status_code", None) in (400, 404):
                self._mark_cooldown(model_name, seconds=3600)
            elif "429" in err_str or "rate limit" in err_str or "ratelimit" in err_str:
                self._mark_cooldown(model_name)
                logger.warning("groq_429_cooldown", model=model_name, cid=correlation_id)
            else:
                logger.error(
                    "groq_failed",
                    model=model_name,
                    error=f"{type(exc).__name__}: {str(exc)[:120]}",
                    cid=correlation_id,
                )
            return None

    # ------------------------------------------------------------------
    # Ollama integration (local LLM)
    # ------------------------------------------------------------------

    def _ollama_process(
        self, text: str, system_prompt: str, mode: str, correlation_id
    ) -> str | None:
        payload = json.dumps(
            {
                "model": self.ollama_model,
                "system": system_prompt,
                "prompt": text,
                "stream": False,
            }
        ).encode()

        url = f"{self.ollama_url}/api/generate"
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=15) as resp:  # nosec B310: URL is localhost-only, validated by config
                body = json.loads(resp.read().decode())
                cleaned = (body.get("response") or "").strip()
                if cleaned:
                    self.last_error = False
                    logger.debug(
                        "ollama_ok",
                        mode=mode,
                        model=self.ollama_model,
                        cid=correlation_id,
                    )
                    return cleaned
                return None
        except Exception as exc:
            self.last_error = True
            logger.warning("ollama_unavailable", error=str(exc), cid=correlation_id)
            return None
