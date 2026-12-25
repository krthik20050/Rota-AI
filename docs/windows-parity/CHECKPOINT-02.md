# Part 2 checkpoint: preserve and recover long dictations

Date: 19 October 2026. Status: implemented and locally validated in source; not packaged or released.

## Problem and outcome

A failure in a later transcription chunk previously discarded the earlier recognized words. Rota now saves the stopped recording before ASR, commits each successful chunk, and resumes from the last committed sample after a failure or application restart. Wispr Flow remains the product benchmark; this closes a reliability gap and does not establish overall parity.

## Implementation

- `desktop/services/dictation_recovery.py`: SQLite journal alongside the history database. Full float32 audio and the session's app/style/provider snapshot are committed before recognition. Each chunk's next sample, text and backend are committed before acknowledging progress. Lists exclude audio payloads from GUI reads.
- `desktop/audio/transcriber.py`: resumable chunk recognition; errors and empty responses for non-silent audio preserve the prior offset. Only digital silence can be skipped. Repeating an unacknowledged provider request can occur after a failed commit; committed words are not appended twice.
- `desktop/app/processor_thread.py`: integrates journal creation/checkpoint/completion. Quiet audio reaches ASR. Saved audio remains if processing, cancellation, or completion persistence fails.
- `desktop/app/recovery_mixin.py` and Home recovery panel: incomplete/ready states, retry remaining audio, copy partial/complete words, and confirmed deletion. Recovery appears before the practice card. Retry completion opens no external target and appends no duplicate history record; the user reviews and copies its output.
- Normal success removes the audio after history persistence. Handled voice commands and confirmed empty/silent results also remove their completed records. Failed edits retain recovery. Cleanup failures retain the record.
- Retry uses the normal duration-scaled 30–300 second deadline. Timeout rejects late results, requests cooperative interruption, and preserves ownership until the worker finishes. Recovery workers are never force-terminated by timeout/cancel/quit paths. Exit checks this before teardown. Finished workers refresh the panel after releasing ownership.

## Review and validation

Independent audio/reliability review: `review-part2.md`. Four initial findings (quiet-speech loss, force termination during persistence, missing retry deadline, completed voice-command retention) were fixed. Five independent regression tests pass.

Integrated command (isolated writable app data; synthetic providers/OS contracts and offscreen Qt):

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:PYTHONPATH='desktop'
$env:APPDATA=Join-Path (Get-Location) 'build/windows-parity-part2-appdata'
.venv\Scripts\python.exe -m pytest desktop/tests tests -q -p no:cacheprovider --basetemp build/pytest-part2-final2
```

Result: **310 passed, 73 skipped**. Ruff passed. Real source desktop smoke exited 0. Actual Qt screens were rendered against synthetic isolated data using `scripts/render_desktop.py`; incomplete/ready recovery and the 860×600 layout were visually inspected. Final artifacts: `build/windows-parity-part2-render-final/home-saved-incomplete.png`, `home-saved-ready.png`, and `home-saved-small.png`.

Regression coverage includes real SQLite reopen/resume through the processing worker; exact remaining samples; failed checkpoint and completion writes; no repeated ASR for a complete checkpoint; quiet speech; invalid audio; deletion; partial/ready/busy UI; stale completion rejection; no automatic retry paste; command/silence cleanup; cooperative timeout/cancel ownership; retry deadline ordering.

## Boundaries and next part

- Recovery starts after capture stops. A crash or power loss during capture is not protected. Full audio is still held in memory until stop, then also stored on disk; no unlimited-duration claim.
- Recovery audio, recognized words and contextual text are local plaintext. Pending records are not silently expired. Recovered output stays until explicit deletion; successful normal dictation clears its recovery audio. Retry may send audio to the configured service. The UI explains retention and retry.
- SQLite commit acknowledgement is tested, not simulated power-loss durability or a packaged upgrade. If journal creation cannot write, ASR does not start for that recording; its in-memory capture has no durable recovery guarantee.
- Permanently hung native inference can retain the worker and block new processing/normal quit. Cooperative timeout prevents late delivery but cannot forcibly stop native inference safely. **Part 3 should isolate blocking inference/cancellation and guarantee bounded worker cleanup**, before starting another feature batch.
- Live microphone quality, provider latency, real application receipt, clipboard formats, installer verification and side-by-side Wispr tasks remain unverified. Continue the remaining ledger in `CHECKPOINT-01.md` after Part 3.

Applied source-only REA routing, ponytail minimal engineering, code-reviewer audit/review, senior-devops verification guidance, and Impeccable recovery UX guidance. No runtime reverse-engineering or competitor-backend claim is made. All changes remain in the existing local working tree; no deployment or installer replacement occurred.
