# Independent Windows integration review

Reviewed 2026-10-18. Scope: injector clipboard restore, completion integration, tray/Bar recovery and outcome presentation. Read-only review of application files using code-reviewer Python/universal guidance, REA source routing and Impeccable product principles. Findings below were sent to the implementation owner for correction. Follow-up status appears below.

## Findings

### P1: chained clipboard writes can lose the user's original clipboard

`desktop/injection/injector.py`: token checks correctly reject stale timers. However, a second injection before the previous restore snapshots the first transcript as `previous_clipboard`, overwriting the pending original clipboard. Example: clipboard A, inject B, inject C within the 3–5 second consumption delay, old timer rejected, latest timer restores B rather than A. Preserve the oldest pending original only while clipboard still equals the previous injected payload and that injection succeeded; respect independently copied user content. Add a chained-write regression.

### P1: new recovery action copies the snippet trigger rather than its expansion

`desktop/app/rota_app.py::_copy_last_dictation` uses `_latest_cleaned_text`; `processing_pipeline_mixin.py` assigns that before `snippets.expand`. History also stores cleaned text. Failed insertion of a spoken signature trigger therefore recovers the trigger, not the intended expanded signature. Cache the final complete expansion for recovery before splitting cursor markers, and avoid re-evaluating dynamic variables at recovery time. A voice-edit command should not replace the last useful recovery payload with the command phrase.

### P2: error tooltip contradicts click-to-copy recovery

`pill_overlay.py::_update_accessibility` appends `Click to open Hub` for all ERROR outcomes even though INSERTION_FAILURE now copies directly. Make that suffix conditional so the tooltip and accessibility description agree with the actual action.

### P2: no-speech outcome clips at maximum allowed text size

`PillOverlay.STATE_WIDTHS` fixes DONE at 150px. An isolated Qt font-metric probe with Windows Segoe UI measured `No speech detected` at 158px for the allowed 18px size, exceeding the entire window. The drawing helper centers text without elision or dynamic width. Derive a minimum width from text metrics plus padding, or elide visually while retaining the complete accessible description.

## Positive checks

- Restore token capture is local to each completion callback; stale callbacks return before clearing newer pending fields.
- Manual tray recovery invalidates a pending restore even when recovery text equals the current injected payload.
- External Windows keystroke delivery uses `Sent`, while direct internal practice insertion can use `Inserted`; this is a more truthful evidence distinction.
- Overlength transcripts are no longer silently truncated at the injector limit.
- A final foreground-window check runs after focus work immediately before paste.
- The new insertion-failure label fits its 220px window at Segoe UI 12, 14 and 18px. The no-speech issue is a different existing label.

## Evidence limits

Source inspection and isolated font metrics establish the issues above. This is not a live microphone, clipboard-content, screen-reader or external-application test. Remaining physical Windows tests include rapid consecutive dictation, remote desktop consumption, focus switches, rich clipboard contents and failed paste recovery.

## Follow-up verification

- Chained clipboard preservation: implementation now keeps the pending original while the current clipboard equals the preceding injected text. Source checked; Windows delivery regression suite passed.
- Expanded recovery: completion now caches `_latest_delivery_text` before cursor splitting; Copy prefers that field and strips the internal cursor marker. Both the failed-expansion regression and an independent direct Copy regression pass; the latter also verifies restore-token invalidation.
- Tooltip: insertion failure no longer receives the contradictory open-Hub suffix. Source checked.
- No-speech maximum-size clipping: fixed using font metrics and padding in dynamic outcome width. Independent 18px Segoe UI regression passes.

Independent test runs: `test_rewrite_sessions.py` plus `test_ui_render.py`: **58 passed**; `test_windows_delivery.py`: **6 passed**. Offscreen Qt, workspace-local fresh basetemp directories, cache plugin disabled. These tests validate mocked completion and delivery contracts, not real cross-app insertion.

Final independent recovery checks in `test_windows_recovery_review.py`: **2 passed**. All four review findings above are addressed in the reviewed source. No blocking issue remains in this bounded review; physical application behavior remains unverified.
