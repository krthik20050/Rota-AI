# Windows daily-use UX refinement

Date: 2026-10-18. Scope: native Home and recording settings, existing theme retained.

Applied Impeccable product/distill and Ponytail: keep existing Qt controls and data bindings, reveal optional complexity only when needed. REA routing uses source analysis because this batch changes the available repository, not a competitor binary. Agent Reach search guidance was loaded; its mcporter backend is unavailable on PATH, so official pages were researched with the available web search tool.

## Implemented

- Home now explains external-app activation once, beside the shortcut. Removed the second slogan and repeated numbered instructions.
- Practice is visibly named as practice. New users see the field and `Try dictation here`; users with history see their latest text without the practice block. `Practice here` reopens it. An explicitly opened practice area stays open when history refreshes.
- Recording settings retain shortcut, hold/toggle and partial text controls. Local Whisper model, decoder quality and CPU threads live under `Advanced transcription settings`. All controls are still created, loaded and saved, including while collapsed. No provider or model defaults changed.

## Verification

`QT_QPA_PLATFORM=offscreen PYTHONPATH=desktop .venv/Scripts/python.exe -m pytest desktop/tests/test_windows_ux.py desktop/tests/test_hub_redesign.py -q -p no:cacheprovider --basetemp build/ux-tests-20261018-b`

Result: 11 passed. New regression checks cover first-use practice, returning-user disclosure and persistence of hidden advanced values after saving. Initial default pytest temp folder was inaccessible; rerun used a new workspace-local temp folder successfully.

These are synthetic Qt checks, not physical-microphone, screen-reader or cross-application typing validation. They do not establish latency or recognition parity with Wispr.

Rendered the modified application using `scripts/render_desktop.py build/windows-ux-after` with offscreen Qt and isolated synthetic data. Visually inspected `home.png` and `settings-0.png`: returning-user practice is collapsed, last transcript and Copy are above the fold, and technical engine controls are hidden while Audio follows the ordinary recording controls. The capture intentionally remains at `Checking readiness`; no device readiness is implied.

## Follow-through

Measure time from shortcut release to useful inserted text; validate microphone readiness and recovery in real Windows applications. Keep returning-user Home quiet. Test disclosure with keyboard and high DPI. Larger gains depend on capture, transcription, cleanup and insertion reliability, not a different color palette.
