# Part 2: resumable audio transcription

Date: 2026-10-19

## Contract

`AudioTranscriber.transcribe_array_with_backend(audio, app_context=None, *, progress=None, checkpoint=None)` accepts session-owned progress:

```python
{"next_sample": 0, "texts": [], "backends": []}
```

The optional dictionary is updated after each successful segment. `checkpoint(candidate)` runs before the dictionary changes; it must save durably or raise. Its lists are copies, preventing callback mutation of the active state. On persistence failure the previous acknowledged segment remains the resume point. This can repeat the unacknowledged ASR request but cannot duplicate committed transcript text.

The caller must bind progress to the exact original audio and serialize access. The transcriber validates offset bounds/types and list contents, but recording identity and durable storage belong to the recovery store. Retrying a complete checkpoint performs no provider calls. Defaults retain existing call signatures and short speech still uses one provider call.

## Failure behavior

A provider exception aborts the operation without returning a partial transcript as complete. Empty ASR output for non-silent audio also fails and preserves the offset. Only peak amplitude at or below 1e-6 counts as safely skippable digital silence; quiet speech is sent to ASR. Silence checkpoints advance the sample offset without adding fabricated text. Existing silence-aware chunk boundaries remain unchanged.

## Verification

Local synthetic-provider tests: 21 passed across `test_transcription_resume.py` and `test_processor_finalization.py`. Coverage includes repeated middle-segment failures, exact remaining-sample retry, no duplicated text, completed retry, failed durable acknowledgement, quiet speech with empty ASR, digital silence, malformed progress, and the short-call path. Ruff passed for both changed Python files.

These tests do not establish live microphone accuracy, provider performance, or Wispr parity. Applied REA source-only routing, ponytail minimal engineering, code-reviewer Python/universal rules, and senior-devops test-gate guidance. No runtime reverse-engineering claim is made.
