# Changelog

## 1.4.0

- Update the website dependencies and resolve the Windows installer through GitHub’s latest published release.

- Edition A brings illustrated headings, labeled navigation and search to the desktop app. History compares original and final text, with saved audio under Saved recordings.
- On Windows, choose middle-click for hands-free dictation. This takes over normal middle-click actions while Rota runs. Scrolling remains available.
- Windows checks editable fields in browsers and desktop apps before delivering text.
- Spoken language selection and local spelling hints improve recognition options. Windows packaging includes both English and multilingual base models.
- Optional cloud spelling hints send selected dictionary terms to the transcription provider. Early cleanup can send an extra draft before you stop recording, even if you cancel.

## 1.3.0

- Dictation starts recognizing speech during pauses. It keeps the complete recording for recovery if a worker times out.
- Long dictations get paragraph breaks. Clean mode formats lists and ordered steps and handles short requests in prompt editors.
- Windows checks the original target before pasting, rechecks brief browser focus loss, and verifies text inserted in Notepad.
- The desktop Hub, compact recording waveform, history and recovery controls have been updated.
- Windows includes the English base.en model for new installations and uses the Rota logo on the taskbar. Existing model preferences are preserved.

Cloud transcription and AI cleanup require configured provider credentials. With streaming enabled, a configured transcription provider can receive completed phrases before recording stops.
