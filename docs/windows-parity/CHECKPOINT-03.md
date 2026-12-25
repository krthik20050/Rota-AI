# Part 3: stop stuck inference safely

Date: 19 October 2026. Status: implemented in the Windows source path and locally validated; not packaged or released.

## Problem

Part 2 protected saved audio by refusing to terminate a Qt thread holding recovery work. A stuck native model/network call could therefore prevent the next dictation or normal quit. Killing that thread risks interrupting user-data writes. Inference now runs in a disposable process; capture and persistence stay in Rota.

## Changes

- `desktop/services/inference_process.py`: one lazily spawned process, reused while healthy. Scalar settings, keys and context travel through an owned local Pipe; live clients/models, locks and database handles do not cross it. Matching requests retain model/client/cooldown caches; changed settings rebuild the affected child service. No key-bearing CLI flags or request files.
- The owning worker checks interruption/deadline every 50 ms. Both send and receive run in a transport thread because either can block on a pipe frame. Cancellation, timeout, crash, stale/malformed response or transport failure stops/reaps the child and joins transport before reuse. Request IDs gate result acceptance. Finite cleanup failures raise and retain ownership rather than pretending the service is free.
- `desktop/audio/transcriber.py`: optional recognition callback isolates each segment. Silence boundaries, original audio, SQLite and acknowledged progress remain parent-owned. Each successful segment commits before its successor starts. Inference has no recovery-store reference.
- `desktop/ai/ai_processor.py`: `persist_learning=False` disables child dictionary/style writes. The child receives current parent dictionary/style snapshots. Only accepted results can trigger parent learning; save failures remain best effort and preserve polished text. Cancellation/deadlines bypass raw-text fallback.
- `desktop/app/processor_thread.py`: normal and recovery workers share the Windows inference service. Other platform paths retain direct calls. Timeout exceptions receive the timeout failure code.
- Processing timeout/cancel/quit no longer force-terminate QThreads. Session identity rejects late paste. Quit subscribes before requesting interruption, checks the finish/connect race and automatically continues after worker completion. Recording/retry is gated while exit is pending.
- `desktop/app/main.py`: small entrypoint dispatches `freeze_support()` before GUI, singleton or native imports. Original startup logic moved intact to `desktop/app/startup.py`. Root `main.py` and the existing PyInstaller spec continue through this wrapper.

## Reusable competitor findings

[WISPR-REFERENCE.md](WISPR-REFERENCE.md) consolidates all supported saved REA findings: package identity, hashes, evidence IDs, integrity mismatch and coverage limits. Dated official-document findings cover detailed clipboard delays, shortcut/state/retry gates, recovery, context, cleanup/formatting, snippets and privacy. Unknown server models/prompts/transport/performance remain unknown. Public documentation is not runtime evidence for installed version 1.6.1147.

Consult that reference before repeating research. No duplicate artifact analysis, live competitor recording or private account access occurred. [README.md](README.md) indexes parts and evidence.

## Review and validation

[Independent review](review-part3.md) resolved blocking pipe transport, learning-save fallback and quit-subscription-race findings. Initial BytesIO garbage-collection warnings after aborted serialization were investigated by dropping retained transport exception tracebacks. Subsequent focused tests passed with that warning category treated as an error: **12 independent tests passed**, no warnings.

Integrated command:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:PYTHONPATH='desktop'
$env:APPDATA=Join-Path (Get-Location) 'build/windows-parity-part3-appdata'
.venv\Scripts\python.exe -m pytest desktop/tests tests -q -W error::pytest.PytestUnraisableExceptionWarning -p no:cacheprovider --basetemp build/pytest-part3-final2
```

Result: **322 passed, 73 skipped**. Ruff passed over desktop and benchmark/render scripts. `python main.py --smoke-test` exited 0 through the revised source entrypoint. No new visual interface was introduced.

Evidence includes real Windows-spawn reuse; deliberate hangs/crashes/stale responses; termination/reaping and fresh requests; a child that announces readiness but never reads a 4 MB audio message; real `_serve` raw-AI dispatch; real ASR settings/cache adapter with a synthetic provider leaf; middle-chunk cancellation with SQLite reopen/resume; rejected AI cancellation; learning-save failures; and the quit callback race. Prior parts remain in the full suite.

## Limits and next problem

- Tests actually spawn/stop Windows processes, but stuck providers are synthetic. Real native inference, live microphone accuracy/provider latency, external target receipt and overall Wispr parity remain unverified. Raw-AI dispatch tests use no network.
- A fresh package and child-dispatch smoke test are required before release because the frozen entrypoint changed. No installer was built/replaced or deployed.
- Recovery begins after capture stops; full capture remains in memory until then. SQLite/filesystem work is outside inference isolation; SQLite retains its finite lock timeout. Disk failure has no recovery guarantee.
- A provider may finish remotely after its local process is stopped; late results cannot paste. Initial process startup adds overhead that must be measured. Reuse avoids repeated native-weight loading; no latency improvement is claimed.
- **Next critical batch: real Windows target/focus/receipt validation.** Exercise short/long dictation, focus changes, cancellation and clipboard ownership across representative applications; fix reproducible insertion failures and preserve copy recovery. A sent shortcut is distinct from observed receipt. Keep broader feature/UI work in later batches.

Applied REA evidence reuse/source routing, ponytail engineering, code-reviewer review, senior-devops test gates and Agent Reach research routing. No new dependency or stack replacement. Existing local Part 1/2 work was preserved.
