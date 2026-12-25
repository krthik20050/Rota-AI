# Pipeline first batch — 2026-10-18

## Changed

The processor now collects audio and submits one full-context final transcription. It no longer runs local Whisper previews or repeated cloud fragments before retranscribing the same recording. Short utterances therefore request ASR once. The transcriber retains its existing silence-boundary splitting near 55 seconds for long recordings; the metadata-returning API now uses that same chunker and reports all backends used in the call, including mixed Groq/local fallback.

ASR timing starts after the capture queue drains, including final array preparation. The telemetry total represents processing stages, not verified stop-to-visible-text latency: GUI dispatch and target receipt are still outside the metric. The retained buffer diagnostic now counts float32 samples correctly. Per-session writing mode/provider fields are passed into cleanup without changing shared processor configuration. Cancellation is checked before recognition and after recognition/cleanup; synchronous provider calls cannot yet be interrupted in flight.

## Validation

`$env:PYTHONPATH = (Join-Path (Get-Location) 'desktop')`

`.\.venv\Scripts\python.exe -m pytest desktop/tests/test_processor_finalization.py -q -p no:cacheprovider`

Nine deterministic tests cover one-pass short and longer utterances, no local previews, capture-free ASR timing, silence, truthful final ASR errors, cancellation after ASR, session-specific rewrite arguments, and complete long-audio chunk coverage with mixed backend attribution, and actual silence-boundary sample integrity. Provider calls are fakes; no audio hardware, network service, installed build, or target-app paste was exercised.

## Remaining boundaries

This is a simpler correct baseline, not the final low-latency architecture for long dictation. Live transcript previews are deliberately absent even when the legacy setting is enabled; constructor/signal compatibility is retained. Long recordings still wait for full finalization after stop and retain duration-proportional audio in memory (with a temporary concatenation copy). The existing chunker has no cross-chunk lexical continuity or overlap stitching. Real speech/accent/code-switching quality, microphone gain calibration, stop-to-visible-text p50/p95, and graceful in-flight cancellation need further work and measurement. No Wispr parity or sub-second claim is made.

Combined regression run: the new suite plus `test_dictation_recovery.py` and `test_controller_stop_flow.py` passed 21 tests. Targeted Ruff checks passed.
