# Installed Wispr artifact evidence

Read-only inspection identified `%LOCALAPPDATA%\WisprFlow\app-1.6.1147\resources\app.asar`. REA analyzed this archive without executing it.

- Archive SHA-256: `1781a9662803aa5af866baabc99f4c389c320fc77d6ad56f167a67992067c639`.
- Parent evidence: `ev_157bffc06c5c128728b849df59c68aada268af5d0afcd5e3160ff39b0e06d030`.
- Summary evidence: `ev_92a7f0d612a75dd360fdcf445b5b06aaca88386ff0daf2032a956d2a9e567f4f`.
- Module-page evidence: `ev_9f7cd6c326d19ea22a974a9a6d1fa898c18df6cf38b239d54ef43c64e091a6cd`.
- Recorder-worklet item evidence: `ev_05aad8b9a4ca578939bd2e4ae756763255dfcfa901783cfe5c79f9e4b755f499`.

Observed: Electron-style ASAR/Chromium packaging, renderer overlay asset, and `.webpack/renderer/dist/recorderWorklet.js` (1650 bytes, content SHA-256 `3cd6c33bc2fcb35337fd1a43896fb92aa89ec3066a9d978fc02d8a5292d18d2e`). These establish packaged structure, not executed behavior or a full transport/pipeline design.

Limitations: initial integrity validation found a declared/actual hash mismatch for unpacked `node_sqlite3.node`. The follow-up explicitly used record-and-continue, retaining this contradiction rather than authenticating the package. Application and semantic coverage are partial due heap/result limits; 228 relevant files and 213 parsed JavaScript files were reported, but the complete graph was not reviewed. No private server models, internal prompts, performance, IPC policy enforcement, or runtime reachability are established. No proprietary implementation code was copied into Rota.

Use official-source product behavior in `feature-matrix.md` for acceptance tasks. Revisit retained evidence only for a specific unanswered architectural question; do not infer hidden implementation details from file names.
