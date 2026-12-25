# Independent Part 2 integration review

Date: 2026-10-19. Scope: recovery store, worker, retry/UI integration, timeout and cancellation. Source inspection plus synthetic-provider tests; no live speech/provider claims.

## Findings at initial review

1. **P1: quiet speech discarded before durable storage.** `desktop/app/processor_thread.py` uses `_SPEECH_RMS = 0.015` to return an empty successful result before creating the recovery record. This bypasses the transcriber's conservative digital-silence policy. A 0.001-amplitude non-silent recording neither reaches ASR nor remains available for retry. Regression: `test_quiet_non_silent_recording_reaches_asr_and_recovery` in `test_part2_review.py` fails on the reviewed implementation. Use a conservative digital-silence check consistently at this outer gate.

2. **P1: timeout force-terminates a worker that may own a SQLite transaction.** `desktop/app/recording_state_mixin.py::_on_processing_timeout` requests interruption then calls `terminate()` after 500 ms. This can interrupt the new durable acknowledgement while its connection/locks are live. Keep cooperative cancellation, invalidate late delivery, and retain the worker reference until it finishes. Report the saved recording and refresh the recovery surface. Existing cancellation helper has the same forced-termination hazard.

3. **P2: retry lacks a processing deadline.** `desktop/app/recovery_mixin.py::_retry_recovery` starts the thread but never starts `_processing_timeout_timer`. A stuck local inference leaves the application processing indefinitely, unlike ordinary dictation. Apply the same bounded cooperative handling to recovery.

4. **P2: successful voice commands retain an unnecessary recovery record.** `desktop/app/processing_pipeline_mixin.py::on_processing_finished` handles successful voice commands and returns before the normal recovery deletion. This leaves completed command audio in the recovery list despite success. Explicitly settle this branch and refresh the recovery list.

## Positive checks

- Actual SQLite store reopen after a middle-segment ASR failure resumes exactly at sample 16 and calls the provider only for the remaining samples. Previously committed text is included once. Backend metadata aggregates across retries. This independent test passes.
- The store returns only after SQLite's transaction context commits; the transcriber invokes the callback before updating acknowledged in-memory progress.
- Retry completion uses a dedicated review/copy handler with no injection or history append, avoiding automatic paste into an obsolete external target.
- Explicit deletion requires confirmation and the active-worker guard prevents deletion while that process is still running.

## Test evidence

Initial independent test run: 1 passed, 1 failed. The failed quiet-speech regression is deliberately retained as an actionable failure until the main agent fixes the outer gate. Review fixes and final rerun results should be recorded below.

## Follow-up resolution review

Reviewed the main agent's fixes after the initial findings. All four initial findings are resolved in the inspected source:

- The worker gate now uses peak amplitude 1e-6 consistently, and the quiet-speech regression passes.
- Durable workers are cooperatively interrupted on timeout/cancel, never forcibly terminated by those paths. Timeout invalidates the session identity before any late completion can deliver. Worker ownership remains until completion, protecting SQLite commits. Exit now guards active durable workers before normal teardown; this exit ordering was source-reviewed.
- Recovery retries start a duration-scaled deadline before starting their worker, capped at 300 seconds.
- Completed voice commands call the recovery-discard helper. Normal finished workers refresh the recovery panel after cleanup, including stale-error cases after timeout.

Independent verification: **5 tests passed** in `desktop/tests/test_part2_review.py`; Ruff passed. Added lifecycle tests prove timeout rejects a late success without injection, retains the running durable worker, does not block on wait/terminate, cooperative cancellation never force-kills that worker, and retry deadlines start before the worker. The earlier actual SQLite reopen/resume and quiet-audio tests also pass.

No remaining blocking finding within this reviewed Part 2 scope. A provider/native inference that never returns can still keep its worker alive after cooperative timeout, so users cannot start overlapping work or quit normally while that worker owns durable work. This preserves safety; interruptible subprocess inference is a separate architectural improvement. These tests use stubs for Qt lifecycle and provider calls, not real hung native inference or microphone validation.
