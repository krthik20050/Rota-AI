# Part 3 independent implementation review

Reviewed 2026-10-19. Scope: Windows inference process, frozen entrypoint,
ProcessorThread integration, durable recovery ownership, cancellation, snapshots
and AI learning. This review uses the engineering/audit skills and REA's
source-repository routing; source analysis does not establish Wispr's internals.

## Findings

### P1: blocking transport can prevent cancellation and deadlines

Initial `InferenceProcess.call()` sends the full request with
`Connection.send()` before entering the cancellable polling loop. A child that
announces readiness and then stalls before receiving leaves a large audio write
blocked after the pipe buffer fills. Request interruption and deadline expiry
cannot execute while that write remains blocked. A blocked receive of a partial
response has the same general transport-boundary risk.

Required check: spawn a child that sends `ready` but never calls `recv`; send an
audio-sized payload larger than the pipe buffer, cancel it, confirm bounded
worker completion and child reaping, then verify the next request starts a clean
child. A test that receives the request before hanging covers inference hangs
but does not cover this transport failure.

Resolved in the reviewed revision: both pipe send and receive now run in one
owned transport thread per exchange. The worker polls cancellation/deadline;
failure kills and reaps the child and joins transport before reuse. Independent
execution of `test_cancellation_breaks_large_send_to_child_that_never_receives`
passed and confirmed a subsequent request can start successfully.

### P2: learning errors discard valid polished text

Initial `InferenceProcess.rewrite()` applies returned dictionary learning and
style persistence without the exception containment used by the original
`AIProcessor.process_text()`. A disk/learning error therefore propagates into
ProcessorThread's generic AI failure handler, which replaces accepted polished
text with the raw transcript.

Regression evidence: `desktop/tests/test_part3_review.py`, two parameterized
cases (`learn` and `save` raising `OSError`), both failed against the reviewed
implementation. The tests use an accepted inference response to isolate this
parent-side persistence behavior; they do not claim to exercise child spawning.

Resolved: learning and profile persistence are now individually best effort.
The same two regressions passed against the revised implementation. Ruff passed
for the independent regression file.

## Confirmed implementation properties

- `app/main.py` dispatches `multiprocessing.freeze_support()` before importing
  `app/startup.py`, avoiding GUI/native imports in a frozen inference child.
- Live model, client and lock objects are not passed through spawn. Child
  service instances are constructed from explicit configuration snapshots.
- The child is reusable across healthy requests and retains local model/client
  caches and provider cooldown state while matching configuration is unchanged.
- Long-session split selection and acknowledged recovery checkpoints remain in
  the parent. Child inference has no SQLite recovery-store reference.
- AI inference receives current parent dictionary and style snapshots and uses
  `persist_learning=False`; accepted learning is applied in the parent.
- ASR snapshots include constructor settings, quality, denoise, key and initial
  prompt. AI snapshots include mode, provider, Ollama configuration and keys.
- Normal and recovery workers receive the same Windows-owned inference service.
- Explicit cancellation and controller timeout invalidate current session IDs
  before accepting late results. No processing path needs QThread termination.
- IPC error responses expose the exception class rather than request payloads or
  credentials. User text and keys travel through the local pipe, not CLI flags.

## Follow-up review: shutdown ordering

The revised single-Quit flow initially connected `worker.finished` after
requesting interruption. A worker finishing immediately on interruption could
therefore emit `finished` before the exit callback was registered, leaving the
app running with `_exit_pending=True`. The independent regression
`test_quit_subscribes_before_interruption_can_finish_worker` reproduced this
ordering failure. Resolution requires subscribing before requesting interruption
and rechecking worker liveness after subscription to cover natural completion
between the first liveness check and the subscription. Pending exit must also
prevent a new normal/recovery worker from starting before queued exit resumes.

Resolved: the callback is registered before capture stop/interruption, worker
liveness is rechecked afterward with a queued exit retry if needed, and normal
recording/recovery entrypoints reject new work while exit is pending. The
independent exit-order regression now passes. History-update blocking resets
the pending flag so the user can retry exit afterward.

The implementation owner additionally hardened pipe cleanup by closing the
Process handle after transport-thread join, stripping transport exception
tracebacks before retaining them, and logging best-effort learning failures.
Final independent follow-up execution ran both `test_part3_review.py` and
`test_inference_process.py`: **12 passed in 14.20 seconds**, with
`-W error::pytest.PytestUnraisableExceptionWarning`. The previous unraisable
warning did not recur under this strict check. Ruff also passed for the owned
independent regression file. The implementation owner separately reported eight
exit/Part-2 regression passes. The initial independent four-test run and warning
are retained below for traceability.

## Evidence limits

Independent focused verification: four tests passed in 3.32 seconds (large-send
cancellation/restart, actual `_serve` raw-AI roundtrip, both learning failures).
The run emitted one `PytestUnraisableExceptionWarning` involving a `BytesIO`
`BufferError` during garbage collection. This was reported to the implementation
owner; exception traceback retention after an aborted pipe send is a hypothesis,
not an established cause. Full-suite results belong in CHECKPOINT-03.

Source inspection and synthetic process tests cannot verify provider accuracy,
live microphone behavior, packaged clean-install behavior or Wispr Flow parity.
The frozen-entrypoint change still needs a fresh packaged smoke check before a
release. Existing provider-side network requests may continue after local child
termination; local cancellation prevents their late results from being pasted.
