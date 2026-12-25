# Windows dictation preview

This is a local engineering preview based on v1.3.0. The public installer has not changed.

## What to try

- Start dictation with a single visible native text editor, or a single accessible field in a Chrome or Edge document. Rota resolves the target before recording. If several inputs are available, select one first. Changing fields before delivery should preserve the transcript for manual recovery.
- Dictate two sentences in a row. The editor should receive a space between them. In a verified native Windows editor, say “change Monday to Tuesday” or “scratch that” in the next recording. The original text must still be immediately before the caret.
- In History, switch between Original and the formatted text. Copy follows the version on screen.
- In Snippets, create a phrase in the Corrections category. For example, map “poll request” to “pull request”. These are case-insensitive whole phrases. Use personal names carefully, since a real word can also be a recognition error.
- Under Settings → Writing, early cleanup is off by default. It needs live transcription, Smart Formatting, Clean mode and a configured cloud provider. A complete prefix of at least 60 words may be sent before recording ends. Cancelling cannot recall the request. If the result is late or the prefix changes, Rota uses the normal full rewrite. This can incur an extra request. AI timeout falls back to local formatting in Clean prose mode.

## Verification and next steps

Run the Windows suite with PYTHONPATH set to desktop and QT_QPA_PLATFORM set to offscreen. Run python -m pytest desktop/tests tests. For the offline speech baseline, run python scripts/benchmark_windows_speech.py MODEL_DIRECTORY with the packaged base.en directory. The benchmark uses 100 synthetic examples and reports normalized word edit distance and decode time. It excludes microphone, VAD, cloud cleanup and delivery.

Real control checks covered Windows Edit, Chrome and Edge on controlled pages. The installed model and the preview model should be compared by hash before comparing latency. Check real voices, cold start, noisy rooms, cloud billing and latency, complex browser editors, and Tab-to-visible-text timing before promoting the preview. Remaining work includes selection-based rewriting, broader application adapters, multilingual evaluation, and fuller History and onboarding design. Avoid replaying an uncertain paste.

## Language, formatting and motion update

The current local build is build/Rota-Windows-Preview/RotaAI/RotaAI.exe. Quit an older Rota instance from the tray before opening this copy. The Windows package includes base.en and multilingual base. Both were checked against scripts/base.en.sha256 and scripts/base.sha256 and opened offline. The app keeps the existing language preference, defaulting to English. Setup and Settings → Dictation → Spoken language offer English (India), automatic detection and specific languages. The advanced model preference is preserved. The effective multilingual model drops the .en suffix.

English (India) uses English recognition with local vocabulary hints and contextual spelling guidance for cleanup. It does not use a separately trained accent model. Tamil and Malayalam use Whisper Large V3 when cloud transcription is configured. Both are experimental. In synthetic trials, Turbo produced good Indian English and Hindi examples. Tamil and Malayalam had word errors even with the full model. Short code-switched clips and unfamiliar names need human evaluation. The local base model was especially weak for Malayalam. A script check rejects clearly incompatible results and extreme repetition.

Clean mode formats lists inside paragraphs, email greetings and closings, and preserves follow-up questions. The animated Home view and compact pill react to microphone levels. Reduced motion retains the static view. Setup includes Tab and F9 shortcuts. History compares original and cleaned text. Dictionary, Snippets and Insights use consistent spacing.

The Windows test run passed 398 tests and skipped 73. The packaged smoke test passed. Synthetic English email audio was sent through the configured transcription and cleanup path without private field content. Desktop previews use demonstration data. This run did not test a real speaker or publish a release.
