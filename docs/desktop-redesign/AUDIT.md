# Rota desktop redesign: audit and decisions

Implemented 2026-10-13 on native PySide6. No website, provider contract, transcription engine, or framework migration. The design is original Rota work: warm surfaces, forest actions, readable system typography, and restrained native behavior.

## Architecture and baseline findings

`main.py` delegates to `desktop/app/main.py`; `RotaApp` owns recorder, model loading, hotkeys, clipboard injection, tray and Qt windows. Local faster-whisper/Silero and optional Groq transcription feed existing optional Gemini/Groq/Ollama formatting, personal dictionary and snippet expansion. Separate SQLite history and session metrics stores persist results. OS adapters handle Windows/macOS/Linux shortcuts and insertion. Desktop has no account/sign-in model, so no fictional authentication was introduced. Existing release workflows package PySide6 and run packaged and installed Windows smoke gates.

The baseline had a large dark dashboard, decorative chart emphasis, duplicated settings/history dialogs, inconsistent styling, an always-open debug window, a two-step setup without a real verified practice result, and navigation excluded from Tab focus. Default Tab conflicted with ordinary field navigation. Recording cancellation lacked a valid listening-to-idle transition. Insertion could report success without checking the result, and transcripts were saved after insertion. Some worker callbacks used QTimer from threads without a Qt event loop. Startup also pruned history using a display preference and seeded synthetic analytics.

Keep Qt: source and packaging already support native window flags, accessible controls, global shortcuts and the ML dependencies. Migrating to Electron/web UI would add another process and rewrite working integration without evidence of benefit. Pages and design tokens are separated from the existing pipeline; legacy dialogs are compatibility wrappers over the shared pages.

## Current benchmark research

Wispr's documentation was studied as a behavior reference, not as an asset source or a locally tested installed app. Its documented cursor-first dictation, push-to-talk, hands-free mode and cancellation informed Rota's activation model and compact status Bar. No branding, screenshots, font files, code, logos or animation assets were copied.

- [Starting your first dictation](https://docs.wisprflow.ai/articles/6409258247-starting-your-first-dictation): keep the current target field; make activation, recording, finishing and insertion explicit; cancellation must stop the session.
- [Hands-free dictation](https://docs.wisprflow.ai/articles/6391241694-use-flow-hands-free): start/finish without holding a key; provide clear ongoing microphone status.
- [Microphone guidance](https://docs.wisprflow.ai/articles/8884408990): input selection and permission recovery are product flows, not an unexplained error.
- [Setup guide](https://docs.wisprflow.ai/articles/3152211871-setup-guide): setup is practical guidance leading into actual dictation.

The supplied Wispr benchmark is 10/10 **as an aspirational reference**, not an independently measured product score. Runtime latency, accessibility and platform parity against installed Wispr were not tested here.

## Final implementation

- Home leads with the configured shortcut/mode, readiness, an actual practice field, and recovery; recent words are secondary. Insights remains available without dominating activation.
- History has search, selectable text, copy, original transcript, restore original, delete confirmation and asynchronous formatting. Date and time range preferences are reversible filters. Formatting a deleted row cannot recreate it. Startup no longer deletes transcripts based on the display range or seeds mock metrics. Existing historical metrics are preserved.
- Settings groups all existing controls into Dictation, Writing, Connections, Applications, Appearance and System. It retains provider keys/tests, model quality, app overrides, startup/audio choices and typography. Microphone discovery and provider tests return through Qt signals. Input selection, reduced motion and resting Bar visibility are persisted and applied.
- Dictionary and snippets preserve their real stores and processing behavior, add keyboard focus and align with the warm design system. Existing Insights charts keep real metrics, reduced motion and native repainting.
- Setup has four resumable steps: shortcut, live microphone test, real pipeline practice, review. Typing sample text cannot verify setup. Closing/skipping incomplete setup preserves progress; reopening completed setup does not erase it. Practice starts runtime preparation, uses the configured model/providers and can be controlled by the chosen shortcut or its button. No text is presented as a transcription unless the pipeline returns it.
- Bar is 34 logical pixels high, resting at 104 wide; activity expands modestly. It is a no-focus topmost tool window with live waveform, stop/cancel controls, transcription/refinement, success and explicit recovery outcomes. Display positions are clamped to available screen bounds; reduced motion stops waveform/geometry activity. Hidden resting preference still permits active/error visibility.
- Escape cancels active recordings through supported Windows/macOS/Linux listeners; idle Escape is not consumed. Wayland portals do not provide arbitrary global Escape observation, so Bar cancellation remains available there.
- New installations use F9; existing shortcut and hold/toggle preferences are retained. Hub navigation supports Ctrl+1 through Ctrl+5 and Ctrl+, for Settings, plus native Tab focus. Debug is available via F12 rather than opening beside the product.
- Completed transcripts are persisted before insertion; if storage fails, unsaved words remain available to copy in the Hub and the UI does not claim they were saved. Failed insertion reports saved recovery rather than success. Known password-style Windows fields and missing/changed target windows are guarded. Clipboard restoration is delayed without sleeping and preserves a later user copy.
- Setup/provider/health callbacks use GUI-thread delivery. Configuration writes use a same-directory temporary file and atomic replace; save failures remain visible. Cancellation invalidates queued processing results and retains live worker ownership until safe cleanup.

## Design contract

See [DESIGN.md](../../DESIGN.md) and `desktop/ui/styles/tokens.py`. Warm background #F7F5F0, near-white surface #FFFEFB, quiet sidebar #EFEEE8, text #242923, forest accent #365B43, visible blue focus #426DAB. Single system-font stack; 14px base, 26px page headings, 12px minimum secondary copy. Four/eight spacing rhythm, restrained six/twelve-pixel corners, no decorative gradients or page-load motion. Native titlebar icons replace unreliable Unicode glyphs. Nondecorative controls retain accessible names and keyboard semantics.

## Same-category quality audit

Scores are subjective engineering/design assessments from source review and actual isolated Qt renders, not user-research measurements. Before scores were recorded from the original implementation; the baseline offscreen font renderer was unreliable, so they are not a pixel-perfect screenshot comparison. Unverified OS/hardware behavior lowers final scores. This delivery does **not** claim the requested minimum 9/10 in every category.

| Category | Before | After | Evidence / remaining gap |
|---|---:|---:|---|
| Visual design | 5 | 9 | Original warm UI; real page renders reviewed |
| Design-system consistency | 4 | 9 | Shared tokens/QSS; retained specialized chart/editor widgets |
| Typography | 5 | 9 | System font, readable sizes; native glyph fixes |
| Spacing/layout | 5 | 9 | 860x600 and 1280x860 renders; scrolling prevents clipping |
| Information architecture | 4 | 9 | Activation Home, dedicated History, six Settings categories |
| Discoverability | 4 | 9 | Shortcut, modes, practice, recovery and help visible |
| Onboarding | 3 | 8 | Real input/pipeline gates; physical permissions not exercised |
| Core workflow | 6 | 8 | Preservation/insertion-result checks; cross-app audio/paste untested |
| Floating interaction | 5 | 8 | Compact no-focus Bar; physical focus and multi-monitor tests pending |
| Settings | 5 | 9 | All controls retained, grouped; live provider authentication untested |
| Feedback/status | 4 | 9 | Truthful readiness and saved insertion-failure recovery |
| Error recovery | 4 | 8 | Cancellation, saved words, atomic config; physical failure matrix pending |
| Keyboard UX | 4 | 8 | Focusable native controls and shortcuts; portal restrictions remain |
| Accessibility | 4 | 8 | Focus rings/names/selectable text/reduced motion; screen reader and high contrast pending |
| Desktop/system integration | 6 | 8 | Qt tray/hotkey/injection architecture preserved; physical OS matrix pending |
| Micro-interactions | 5 | 9 | Focus/hover/copy feedback; activity-only reduced-motion-aware animation |
| Performance perception | 5 | 8 | Fast measured unloaded source startup; loaded-model/audio CPU and latency pending |
| Overall polish | 5 | 8 | Complete screens and regression gates; real-device sign-off remains |
| Quality relative to reference | 4 | 8 | Documented behavior implemented; no measured Wispr runtime comparison |

Mean of these 19 categories: **Rota before 4.6/10; Rota after 8.5/10. Wispr benchmark 10/10 reference.** Raising runtime categories to 9 requires the live verification matrix below, not inflating the score.

## Validation and remaining verification

- Full desktop suite: **232 passed, 73 platform-specific skipped** on Windows, using the repository virtual environment; localhost single-instance test ran outside restricted socket sandbox.
- Ruff: desktop and render harness clean. Existing desktop-page smoke now cycles every Hub page; source smoke exit 0. Actual RotaApp startup/clean exit also passed with isolated APPDATA and no speech model loaded.
- 36 real Qt screenshots captured with synthetic History and isolated dictionary/snippet stores; reviewed Home, sizes, History, every Settings category, personalization, Insights, all four setup steps and Bar outcomes. Representative screens are in [screens](screens). No physical microphone or cloud providers were exercised by this harness.
- Measured full source construction: first process 1,641.3ms; repeat 1,498.4ms. RSS 133.3/133.6 MiB; idle CPU 0.0% in each 3-second sample. Scope: offscreen first-run setup, no loaded model. These are not OS-cache-cleared cold-start, production idle, recording CPU, or transcription-latency claims.
- Latest isolated Hub construction/show: 359.1ms, with installed system fonts and synthetic data. This includes widget creation and first render, not audio activation.
- Windows PyInstaller build and final bundle smoke status are recorded in [QA.md](QA.md). No public deployment/release or installer installation is implied.

Manual sign-off still needed: real microphone input/device switching, secure browser password fields, hold/toggle/abort against actual global hooks, speech/model download and cloud failures, paste into Notepad/browser/Office/terminal with changed/closed target, clipboard consumption at slow targets, suspend/wake, display disconnect and scaling, screen-reader/high-contrast/200% scaling, loaded-model idle/recording CPU/RAM and p50/p95 activation/transcription/insertion latency, clean installed Windows test, actual macOS/Linux/Wayland behavior. Known secure Win32 checks do not prove every renderer's password-field detection. SQLite transcripts remain plaintext locally and existing count limits remain; no encrypted-history promise is made.
