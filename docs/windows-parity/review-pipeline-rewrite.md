# Independent pipeline/rewrite review — 2026-10-18

## Scope and conclusion

Reviewed the stable rewrite routing and session snapshot patch independently of its author, and rechecked the ASR chunker after integrating its metadata return. Source and deterministic tests support the correction of rotating successful providers, duplicate short-utterance recognition, and delayed/shared app preferences. This is not runtime proof of speed, transcript quality, or parity with Wispr Flow.

## Actionable findings

1. **High, resolved during review: local rewrite could enter a cloud structural pass.** `desktop/ai/ai_processor.py` `_run_structure_pass` originally called `_cloud_cascade` unconditionally, even when `process_text` received the session override `ai_provider="ollama"`. With saved cloud keys and sequential-list text, this can send a local rewrite to a cloud service. This predates the patch, but the new session override must honor the same boundary. The owner added an explicit Ollama structural route and a no-cloud regression test. Independently inspected the fix and reran the combined suite successfully.

2. **Medium, remaining long-session recovery gap:** `desktop/audio/transcriber.py:502-507` accumulates successful chunk transcripts in a local list. A later chunk exception exits without returning the earlier text; a successful empty response also silently omits that chunk. No partial-result/audio retry record is returned. This is existing chunker behavior, and removal of speculative fragments means there is no alternate preview result to salvage. Preserve an explicit incomplete result with failed segment bounds, or retain audio for retry; never present a partial transcript as complete. No change made here because that recovery contract crosses worker/history/UI boundaries.

3. **Medium, resolved during review: test isolation:** the first combined run had 48 passes and three failures. Two new delivery tests supplied an unspecified Mock cursor marker, causing a TypeError before delivery. The older Groq-to-8B test inherited a configured Gemini environment key, so the intentional cross-provider second attempt reached an unmocked network function. The socket was blocked. The owner added an explicit marker and isolated provider keys. The rerun passes. Unit tests must not depend on local credentials or make provider requests.

## Defaults, fallback and leakage

- Session mode/provider are resolved in `_start_streaming_processor` before worker start. Strings are snapshots, so later configuration edits cannot alter the running session. Completion no longer mutates shared AI defaults.
- Success returns to the preferred primary next time. Actual request attempts are capped at two per cascade; cooldown/quota skips do not count. A structure pass can run a second cascade, so this is not a two-request cap for the whole dictation.
- Removing implicit Ollama probing after failed cloud attempts is intentional. Explicit Ollama remains selectable.
- A missing preferred-provider key still produces rule-based cleanup even if another provider key exists (`_backend_for`). This is pre-existing policy, not a new regression; users must choose auto/another provider to use it. Invalid per-app provider strings take that same fallback.
- Six-second per-request timeout is not a hard whole-session deadline. Mutable latest model aliases and extra structural cleanup remain consistency/latency boundaries.

## Long-audio sample integrity

The chunker takes `audio[start:split]`, then uses exactly `start = split`. Its non-advancing guard forces progress. There is no sample overlap and therefore no transcript deduplication algorithm. A new deterministic test exercises the actual silence finder with 120 seconds of synthetic samples and quiet spans around 53 and 106 seconds: concatenating delivered provider segments exactly reproduces all input samples. A separate fixed-boundary test validates mixed Groq/local attribution and coverage.

This proves sample partitioning only. It does not prove word continuity at a split through speech, cross-segment context, accuracy on pauses, or recovery from partial provider failures. The +/-5-second search can make a segment longer than nominal 55 seconds; this remains far below the stated upload limit at this sample format.

## Validation ledger

- Initial cross-review run: `test_processor_finalization.py`, `test_rewrite_sessions.py`, `test_ai_processor.py`: **48 passed, 3 failed**; failures described above.
- Nine focused pipeline tests include the actual silence-boundary sample-integrity check.
- No installed package, physical microphone, provider quality benchmark, or real external paste was exercised by this review.

Final independent rerun after owner fixes: **52 passed** across the three suites above, using `-p no:cacheprovider`. The local-provider routing and test-isolation findings are resolved. The long-session recovery/lexical-continuity limitations remain open and explicitly prevent a parity claim.
