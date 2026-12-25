# Windows dictation parity: execution brief

## Current checkpoint

Parts 1–3 are implemented and locally validated; see `README.md` and `CHECKPOINT-03.md` for the latest result. Consult `WISPR-REFERENCE.md` before repeating competitor research or artifact analysis. Resume next with real Windows target/focus/receipt validation. Keep completing one reviewed batch at a time. Overall Wispr parity remains unverified.

## Mission

Build Rota into a dependable Windows voice-typing tool for a person who uses speech instead of a keyboard throughout the day. Wispr Flow is the sole product benchmark. The user should speak naturally and receive usable text in the intended application, without managing transcription engines or reading background technical status. Longer usage is valuable only when accuracy, responsiveness and recovery remain dependable.

## Scope and authority

Implement and review changes in the existing repository. Prioritize Windows; do not spend this program adding macOS/Linux features or removing existing platform code. Preserve working integrations, user data and teammate work. Keep Python/PySide6 unless measurements demonstrate a limitation that requires replacement. Do not copy proprietary code, branding or assets. Inspect public documentation and locally installed shipped artifacts to understand behavior; clearly distinguish observation, inference, unknown backend internals and measured performance.

## Required product journey

Install -> choose microphone/shortcut -> speak one sentence -> see it land -> keep working. Everyday use centers on a focus-preserving Bar, global activation, reliable capture, intent-preserving output, and immediate recovery. Home and Settings are secondary. Hide implementation detail under Advanced; reveal actionable errors only when needed. Support hold/toggle, cancellation, history, personal vocabulary, snippets, app-aware styles and editing as documented by the feature matrix. Do not call a feature complete merely because a similarly named module exists.

## Engineering priorities

1. Correct session ownership, settings snapshots, capture/stop timestamps and provider attribution.
2. Remove redundant ASR and incidental local inference from cloud dictation; preserve context and long-recording correctness.
3. Use a stable evaluated rewriting primary with failure-only bounded fallback. Preserve raw text on failure, names/numbers/meaning, and user's selected mode.
4. Protect target focus and clipboard ownership. Avoid arbitrary target selection, silent truncation, duplicate pastes, false confirmation, or lost text. Distinguish attempted delivery from observed receipt.
5. Establish repeatable Windows accuracy, intent, latency and insertion evaluations. Separate mocked contracts, offscreen UI, packaged smoke, live provider, and physical desktop evidence.
6. Refine first-run and daily-use UX based on actual rendered application screens and task completion.

## Expert review and work records

Use independent audio/pipeline, Windows integration, and product/UX assessments. Assign explicit file ownership for parallel implementation. Every batch records problem, change, regression checks, review findings, resolution, and remaining limitations under this directory. Cross-review changes before declaring the batch validated. Fix blocking findings and rerun affected checks. Do not fabricate expert credentials or user-study results.

## Acceptance standard

Wispr parity remains unproven until repeatable side-by-side Windows tasks establish it. Capture activation delay and release-to-final-text p50/p95, raw recognition accuracy, final intent preservation, correction effort, insertion success, cancellation/recovery, long dictation and restart behavior. Use a shared consented audio corpus covering the user's accents/languages, proper names, code-switching, numbers, short messages and long prompts. Never call mocked timing a latency benchmark or an offscreen render an installed-app test.

## Deliverables

- Maintained feature matrix with official source links and explicit implemented/partial/missing/unverified states.
- Architecture decisions explaining tradeoffs and alternatives.
- Working incremental changes with regression tests and independent review.
- Before/after real UI renders and Windows verification records.
- A precise remaining-work ledger. No unsupported claim of unlimited provider capacity or achieved competitor parity.

## Initial architecture decision

Retain the existing native shell and platform adapters. Stabilize the path inside the current session/worker model before introducing new services or a new UI framework. A single full-context final transcription is the first correctness baseline; it is not the final solution to long-recording release latency. Evaluate bounded incremental transcription with context/reconciliation against that baseline before replacing it. Provider rate limits remain external constraints even when Rota imposes no subscription quota.
