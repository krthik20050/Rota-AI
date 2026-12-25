# Checkpoint 01: dependable dictation baseline

Date: 19 October 2026. Status: implemented and locally validated, not released.

The user requested sequential, completed parts. This checkpoint closes work already underway; no additional feature expansion is part of it. Resume from this file rather than restarting the investigation.

## Critical fixes completed

1. Removed duplicate local preview, fragment and tail recognition before full final recognition. Short dictations now perform one final ASR call. Existing long-audio splitting remains.
2. Replaced successful rewrite-model rotation with a stable preferred primary and bounded failure-only fallback. Explicit Ollama remains local for the additional structure pass.
3. Captured per-app provider/mode settings before processing, preventing completion-time mutation and leakage into the next dictation.
4. Separated ASR time from recording duration; recorded monotonic stop-to-paste-attempt timing and rolling p50/p95, with missing samples distinct from zero.

## Supporting work already completed in this batch

- Clipboard restore callbacks carry operation tokens; consecutive dictations retain the original clipboard baseline; later user copies are respected.
- Recheck the foreground target just before paste; overlength text is preserved rather than silently truncated. External delivery says Sent, not confirmed Inserted.
- Copy last dictation is available from the tray; insertion-failure Bar click copies the expanded payload with internal cursor markers removed.
- Daily Home prioritizes recent text and the global shortcut; practice is explicitly labeled. Engine controls are under Advanced. Unavailable live-preview control is hidden while compatibility remains.
- Bar outcome widths accommodate the supported larger font.
- Saved master prompt, official-source feature matrix, specialist work logs, independent review findings, and an offline benchmark scorer for future recorded observations.

## Verification

Final integrated command:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:PYTHONPATH='desktop'
$env:APPDATA=Join-Path (Get-Location) 'build/windows-parity-appdata'
.venv\Scripts\python.exe -m pytest desktop/tests tests -q -p no:cacheprovider --basetemp build/pytest-parity-checkpoint
```

Result: **295 passed, 73 skipped**. Ruff over desktop and benchmark code passed. Git diff whitespace check passed (line-ending normalization warnings only). Source desktop smoke exited 0 using isolated APPDATA and offscreen Qt. Earlier current-source renders were inspected at `build/windows-parity-render`. Final follow-up hid the unavailable preview control and added a visibility assertion: **3 focused tests passed**. Final renders are at `build/windows-parity-checkpoint-final`.

Independent reviews are recorded in `review-pipeline-rewrite.md` and `review-windows.md`. They found and resolved local-mode cloud routing, clipboard chaining, expanded-snippet recovery, contradictory tooltip and outcome-width issues. Tests use controlled fake providers/OS calls and offscreen Qt. No real clipboard or external app receipt is established by them.

## Limits and next parts, in priority order

1. **Long-dictation data preservation:** later-chunk failures can still lose earlier recognized chunks; implement explicit partial-result/audio-retry handling before performance optimization. Long audio is still retained in memory and finalized after stop. No unlimited-duration or live-preview claim.
2. **Cancellation and deadline safety:** native/network work cannot yet be interrupted safely at every point; remaining force-termination paths need removal with ownership and stale-result regressions.
3. **Windows receipt and context:** validate actual insertion/focus/clipboard behavior across real apps, then improve cursor-relative context and target-specific receipt checks. Rich clipboard formats remain a gap.
4. **Measured speech quality and latency:** capture a shared spoken corpus, run Rota/Wispr on the same Windows tasks, use the scorer with human intent judgments. Provider availability and actual p50/p95 remain unmeasured.
5. **Remaining feature/UI parity:** proceed one feature at a time using `feature-matrix.md`, each with review, tests and a new checkpoint.

The next implementation part should be item 1. Do not claim Wispr parity, live speed improvements, packaged verification or release completion from this checkpoint. The changes are in the local working tree; no deployment or installer replacement occurred.
