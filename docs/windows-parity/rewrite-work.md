# Rewrite routing and session correctness

## Changes

- Each dictation snapshots the configured writing mode and provider, including
  the captured app's override, before starting its worker. Completion no longer
  changes the shared AI processor's defaults for the next app.
- `process_text` accepts a provider override and carries it through the optional
  structure pass. Explicit Ollama also keeps the structure pass local, even when
  cloud keys are configured. Writing mode remains a per-call override.
- Successful requests return to the same preferred primary on the next call.
  Gemini uses the existing Flash alias; Groq uses the existing 70B model.
  A failed primary can try the other configured provider, or a secondary model
  when only one provider is configured. Pro is removed from dictation fallback.
- A cascade makes at most two network attempts. Model cooldowns and provider
  quota checks remain in place; skipped requests do not consume an attempt.
  Gemini has a six-second socket timeout, matching the existing Groq request
  timeout. Groq SDK retries are disabled so they do not multiply attempts.
- Exhausted cloud attempts return rule-based cleanup. Ollama runs only when
  explicitly selected, rather than being probed after every cloud failure.
- External paste attempts say "Sent"; verified internal practice insertion says
  "Inserted". Saved insertion failures offer "Couldn't paste · Copy". Clipboard
  restoration captures the injector's generation token and delay, so a later
  operation cannot be restored by an older callback. Internal insertion does not
  schedule clipboard restoration.

## Verification

Local Windows, synthetic/mocked providers, 2026-10-18:

```
PYTHONPATH=desktop QT_QPA_PLATFORM=offscreen
python -m pytest desktop/tests/test_rewrite_sessions.py desktop/tests/test_ai_processor.py desktop/tests/test_ai_processor_advanced.py desktop/tests/test_dictation_recovery.py -q -p no:cacheprovider
69 passed
```

Regressions cover stable primary selection, failure-only fallback, two-attempt
limit, cooldown/quota skips, no implicit Ollama probe, provider/mode isolation,
structure-pass provider inheritance, SDK retry disabling, and preferences
captured before worker start, local-only structure routing, delivery labels, and
captured clipboard restore tokens. Existing processor/recovery tests also pass.

## Limits

This is attempt-bounded fallback, not a hard wall-clock deadline: socket timeouts
do not guarantee a strict total request duration. The optional structure pass
still has its own cascade. No live provider quality, latency, microphone capture,
or cross-application insertion was measured by these tests. Reducing retries
trades some recovery opportunities for earlier usable fallback text. Model
aliases are unchanged and still need live provider evaluation against a corpus.
