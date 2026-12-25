# Wispr Flow: reusable Windows evidence reference

Consolidated: **19 October 2026**. Scope: Windows individual dictation, including recovery, formatting, context and the supporting desktop experience. Read this document before repeating competitor research. It contains the findings currently supported by saved REA evidence and official documentation, plus a precise unknowns ledger. It is not a claim that every detail of Wispr has been recovered.

## How to use this reference

Search the finding IDs below. Follow the local evidence index for original investigation scope; follow a public link only when an unresolved implementation question requires more detail or a changing product detail needs refreshing. Existing REA analysis should be paged from retained evidence, not rerun wholesale.

Evidence labels:

- **ARTIFACT**: observed in the identified installed package through saved static REA analysis. This does not establish executed behavior.
- **DOC**: described by an official product document. This is a published behavior contract, not a local runtime test or a private implementation disclosure.
- **INFERENCE**: a design implication drawn from observations; it is not a Wispr implementation fact.
- **UNKNOWN**: the inspected evidence cannot answer the question.
- **ROTA**: our implementation/checkpoint evidence, included only to translate benchmark findings into work.

Public pages were retrieved on 19 October 2026 through the web reader after Agent Reach's Jina Reader route returned no content in this environment. No authenticated competitor session, audio upload, account change or live competitor test was performed. Relative page-update labels below are recorded as displayed, not converted into exact publication timestamps. Public documentation is not pinned to the installed package version; a page may describe a newer rollout or a plan-specific capability.

## Evidence index and provenance

| ID | Evidence | Date/version | Supported scope |
|---|---|---|---|
| A01 | [Installed artifact report](competitor-artifact-evidence.md) | Existing inspection, consolidated 19 Oct; installed path identifies 1.6.1147 | Static package and recorder-worklet observations; partial graph |
| L01 | [Initial quality audit](../wispr-parity-audit-2026-10-18.md) | 18 Oct 2026 | Rota source findings, synthetic Qt review and then-current public benchmark |
| L02 | [Feature matrix](feature-matrix.md) | 18 Oct 2026 baseline | Capability comparison; status predates subsequent checkpoints |
| L03 | [Part 1 checkpoint](CHECKPOINT-01.md) | Source implementation checkpoint | Finalization/routing/measurement/UX fixes |
| L04 | [Part 2 checkpoint](CHECKPOINT-02.md) | 19 Oct 2026 | Local stopped-audio journal, resumable chunks and review/copy recovery |
| L05 | [Evaluation protocol](BENCHMARK.md) | Repository protocol | WER, intent review, latency and actual target receipt methodology; no measured parity results |
| P01 | [Paste troubleshooting](https://docs.wisprflow.ai/articles/7971211038-Fix-text-not-pasting-after-dictation) | Retrieved 19 Oct; displayed updated 3 days ago | Windows clipboard, destination and recovery behavior |
| P02 | [Retry and recovery](https://docs.wisprflow.ai/articles/2503460374) | Retrieved 19 Oct; updated 2 days ago | Desktop retry eligibility, state gates and copy versus paste |
| P03 | [Restart/reset](https://docs.wisprflow.ai/articles/2999006910) | Retrieved 19 Oct; updated 1 day ago | Normal quit, interrupted capture, storage and startup failures |
| P04 | [Context Awareness](https://docs.wisprflow.ai/articles/4678293671-Context-Awareness) | Retrieved 19 Oct; updated 9 days ago | App categories, field text, privacy and platform exclusions |
| P05 | [Auto Cleanup](https://docs.wisprflow.ai/articles/4283510616-Auto-Cleanup%3A-control-how-much-Flow-edits-your-dictation) | Retrieved 19 Oct; updated 10 days ago | Cleanup levels, raw fallback and original-text restoration |
| P06 | [Smart Formatting and Backtrack](https://docs.wisprflow.ai/articles/5373093536-How-do-I-use-Smart-Formatting-%26-Backtrack) | Retrieved 19 Oct; updated 9 days ago | Corrections, punctuation, styles and formatting constraints |
| P07 | [Command Mode](https://docs.wisprflow.ai/articles/4816967992-How-to-use-Command-Mode) | Retrieved 19 Oct; updated 15 days ago | Activation, cancellation, editing/search and shortcut validation |
| P08 | [Snippets](https://docs.wisprflow.ai/articles/5784437944-create-and-use-snippets) | Retrieved 19 Oct; updated 23 hours ago | Static/rich-text expansion, matching and entry limits |
| P09 | [Data settings](https://docs.wisprflow.ai/articles/9609615338-Private-Cloud-Sync-and-Data-Sharing-preferences-in-Wispr-Flow) | Retrieved 19 Oct; updated 20 hours ago | Independent model-improvement/storage settings and account policies |
| P10 | [Security/privacy overview](https://docs.wisprflow.ai/articles/3467817258-security-and-compliance-faq) | Retrieved 19 Oct; updated 3 days ago | Cloud processing, encryption, export and service boundaries |

Previously cited but **not refreshed in this consolidation**: [100+ language developer page](https://wisprflow.ai/developers), [India offering](https://wisprflow.ai/india), [shared dictionary/admin page](https://docs.wisprflow.ai/articles/9639977157-view-shared-dictionary-words-and-snippets-in-the-admin-portal), and [iOS audio playback](https://docs.wisprflow.ai/articles/7143508770-play-back-your-recordings-from-history-on-ios). Use L01/L02 for their historical claims. The iOS playback page is not proof of Windows playback behavior. Pricing, availability and plan entitlements require refresh before a product promise.

## Static REA findings: exact retained identity

**ARTIFACT A01 / WF-A01.** Selected archive:

`%LOCALAPPDATA%\WisprFlow\app-1.6.1147\resources\app.asar`

Archive SHA-256:

`1781a9662803aa5af866baabc99f4c389c320fc77d6ad56f167a67992067c639`

Retained REA evidence references:

| View | Evidence ID |
|---|---|
| Parent analysis | `ev_157bffc06c5c128728b849df59c68aada268af5d0afcd5e3160ff39b0e06d030` |
| Summary | `ev_92a7f0d612a75dd360fdcf445b5b06aaca88386ff0daf2032a956d2a9e567f4f` |
| Module page | `ev_9f7cd6c326d19ea22a974a9a6d1fa898c18df6cf38b239d54ef43c64e091a6cd` |
| Recorder-worklet item | `ev_05aad8b9a4ca578939bd2e4ae756763255dfcfa901783cfe5c79f9e4b755f499` |

**ARTIFACT WF-A02.** Electron-style ASAR/Chromium packaging, a renderer overlay asset, and `.webpack/renderer/dist/recorderWorklet.js` were observed. Worklet size: **1,650 bytes**. Worklet content SHA-256:

`3cd6c33bc2fcb35337fd1a43896fb92aa89ec3066a9d978fc02d8a5292d18d2e`

**ARTIFACT WF-A03.** Analysis reported 228 relevant files and 213 parsed JavaScript files. Complete semantic/application graph review was limited by heap/result constraints. These counts do not imply every feature was traced.

**ARTIFACT WF-A04.** Initial integrity validation found a declared/actual hash mismatch for unpacked `node_sqlite3.node`. Follow-up deliberately recorded and continued past the contradiction. This is not package authentication, proof of malicious modification, or proof of a particular database schema.

**UNKNOWN WF-A05.** Package structure does not establish live worklet use, audio sample rate, buffer cadence, VAD thresholds, IPC enforcement, streaming protocol, endpoint availability, private prompt chain, model provider, server architecture or real performance. An asset's presence does not establish reachability. No proprietary implementation code was copied into Rota.

**INFERENCE WF-A06.** Electron packaging does not imply that migrating Rota from PySide6 would fix our pipeline. L01 found avoidable execution order and contract problems in our source; L03/L04 repair specific examples while retaining native Qt. This is a decision about Rota, not a benchmark of framework speed.

## Windows behavioral finding ledger

### WF-01: insertion and clipboard timing — DOC P01

- Default Windows recovery bindings: paste last transcript **Alt+Shift+Z**; copy **Alt+Shift+X**. Tray and Bar context menus expose paste recovery.
- Successful insertion restores supported previous clipboard contents unless the user copied something newer. Ordinary delay is about **0.5 seconds**; Outlook, Word and WhatsApp use about **3 seconds**; remote viewers about **5 seconds**.
- Supported restoration includes text, HTML and common images. File drops, PDF, RTF, wave audio, CSV and other unsupported formats are excluded.
- Failed insertion can leave the transcript on the clipboard. A recovery notice with no produced text can leave the clipboard untouched.
- Windows privilege mismatch can block insertion; some terminals/IDEs need a different paste shortcut. A privilege warning can also appear despite delivery, so users should inspect before repeating.
- History can copy rich text plus plain-text markdown. Long output can arrive in pieces; partial insertion is possible.

### WF-02: retry, recovery and session state — DOC P02

- Retry requires connectivity and locally available audio on the recording device. History retries update the existing row and require manual copy/paste; error-notification retry can paste.
- Audio retry window: **14 days**. Inline failed/empty retry also needs **5 seconds** of audio; dismissed/interrupted Recover has no such minimum. Dismissed capture under **0.5 seconds** is not saved.
- Retry reuses original app, website and context; dictionary replacements/casing are not reapplied. Failed retry preserves original History content.
- New recordings are rejected while an earlier dictation starts, stops, processes or retries. They are not queued. Long recovery can take minutes.
- Escape cancellation offers Undo, which re-transcribes/pastes saved audio. Paste Last Text cancels processing first and can retry cancelled/failed/unintentionally unformatted output; formatted/empty results follow different reuse rules.
- Copy Last Text is plain text and does nothing without a last transcription. A blocked-paste notice does not prove the destination is empty.

### WF-03: restart, shutdown, storage and update — DOC P03

- Closing the Hub is different from quitting. Windows quit/update controls are available from the system tray.
- Normal quit, Windows shutdown and sign-out attempt to save active captured audio and other work. Saving may fail; forced shutdown/crash can lose unfinished capture. Recovery transcribes saved audio rather than resuming recording.
- Never-store policy prevents local recovery; a 24-hour local deletion policy shortens availability. Desktop History should not be assumed to return from an account after reset/reinstall.
- Installing an update can quit immediately; an active recording produces a restart warning about unsaved audio.
- Storage errors distinguish corruption, read-only data and full disk. Confirmed startup corruption or unresolved read-only storage can trigger local-data deletion/restart; full disk otherwise leaves data intact.
- Stalled desktop startup has a failure screen after **20 seconds**; storage notifications are generally limited to once per minute.
- The document identifies non-x64 Windows as unsupported. This is a documented requirement, not a local architecture compatibility test.

### WF-04: context and cursor-aware formatting — DOC P04

- Enabled by default; categories are Email, Work messaging, Personal messaging and Other. Browser sites can be recognized independently of the browser; slow identification falls back.
- Context is text-based, not screenshots. Near-cursor data can include before/selection/after text and visible names. Windows conversation context and element descriptions are excluded as Mac-only capabilities.
- Mid-sentence continuation adjusts casing/spacing; proper names can preserve capitals. On Windows, label-only placeholders count as empty; Notion can skip formatting for short/placeholder-like context. Windows Missive desktop is Other.
- Context acquisition is skipped if too slow. System processes, Flow, banking/financial apps, sensitive/numeric fields and URL bars have exclusions.
- Context off still sends app/domain; immediate cursor text stays local for casing/spacing/punctuation. Command editing still sends edited text. Dictation-specific captured text/names are cleared at completion.
- Cursor/Windsurf file tagging excludes terminals, dictionary-substituted output, disabled tagging, and filenames lacking an extension or valid letter-start/no-space form.

### WF-05: cleanup choices and original text — DOC P05

- Windows cleanup levels: **None**, **Light**, **Medium**. Light is used when unset. None retains raw fillers/false starts; Light fixes grammar/removes fillers; Medium can reword for clarity while preserving meaning.
- A former High preference displays as Medium; High is no longer selectable.
- Style → Auto Cleanup is marked Beta. Selection applies to the next dictation across apps without restart.
- Home recent dictation menu provides Undo AI edit to restore pre-cleanup text. Windows Ctrl+Z can undo pasted text immediately afterward.
- No-AI transcription format, Command Mode and recognized AI-app destinations can bypass formatting. Formatting failure returns raw transcription.
- Raw dictations still count toward the documented **2,000 words** for Voice Profile. That threshold does not explain profile construction or model architecture.

### WF-06: corrections, punctuation and style — DOC P06

- Smart Formatting is initially on. It handles grammar, fillers, punctuation and capitalization; documentation explicitly separates it from correcting misheard words.
- Number/sequence language can create lists. Spoken punctuation, line-break and paragraph commands provide control; break commands work independently of Smart Formatting.
- Backtrack uses the whole dictation to interpret clear self-correction. Meaningful uses of correction-like words must survive.
- Rich text distinguishes line/paragraph breaks; plain-text output removes empty lines. Automatic em dashes are avoided, and explicit naming can still fail.
- Trailing-period removal: Formal never; Casual up to ten sentences; Very Casual broadly; Excited/unset up to two in messaging. Selection and existing sentence punctuation alter eligibility; abbreviations, URLs and decimals can affect sentence counts.
- Undo/Redo AI edit switches saved original/formatted text without new ASR. Formatting failure uses raw text. Explanatory feature notices are bounded and mutable through notification settings.

### WF-07: command activation, cancel and shortcuts — DOC P07

- Desktop Command Mode is experimental and off initially, with subscription/trial eligibility. Windows default: **Ctrl+Win+Alt**.
- Hold, speak instruction, release. Selected/field text accompanies instructions; selection-copy fallback is documented. Results bypass normal formatting. Search opens Perplexity; ordinary dictation trigger words do not activate desktop Command Mode.
- ESC or Backspace cancels; custom Cancel replaces ESC. Release before listening cancels. A double-press inside **500 ms** locks hands-free; a third press in that window dismisses. Recording warns at 19 minutes and stops at 20.
- Shortcuts allow at most three keys and four bindings per action; Cancel permits one. Duplicate/reserved combinations and both sides of one modifier are rejected. Last Command binding cannot be removed.
- Supported mouse buttons can activate; Windows F1–F24/numpad combinations are supported. Caps Lock alone is restricted to push-to-talk/hands-free, and Escape alone to Cancel.

### WF-08: snippets, matching and rich text — DOC P08

- Personal snippets are available on all plans. Desktop supports static expansions, not dynamic dates. Snippets can occur alone or within a sentence; saved expansion casing survives.
- Trigger cap: **60 characters**; desktop expansion limit: **4,000 including formatting**. Import accepts up to **3 MB / 1,000 entries**. Triggers are trimmed and invalid/duplicate entries rejected.
- Speaking is case-insensitive. Personal entries beat team entries; conflicting matching favors the longest trigger. Standalone triggers tolerate punctuation/spacing; in-sentence matching respects internal punctuation and word boundaries, including underscore/digit boundaries.
- Editor supports bold, italic, lists and links. Formatting depends on destination support and falls back to plain text in documented combinations, including repeated same-trigger use and hyperlink-signature mixtures.
- Account snippets sync separately. An organizational Snippets UI restriction can hide editing/import/sharing while already-saved snippets continue expanding.

### WF-09: independent data controls — DOC P09

- Model-improvement permission and dictation cloud storage are separate account controls. Both normally start on unless restricted; cloud-storage availability varies by account.
- Disabling improvement does not disable cloud processing. Usage metadata can still upload; reporting a transcript separately permits retention/training/evaluation.
- Organization policies and signed BAAs can lock controls. Account/organization policy refresh occurs without necessarily restarting; connection failure does not remove cached organizational restrictions.
- Dictation cloud storage governs dictation, not Notetaker. The document describes cloud history access, while P02/P03 warn that local audio/history do not automatically sync or restore. Treat cloud availability and device-local recovery as distinct; do not promise universal restoration.
- Signing out changes local preference/account state; users should inspect settings after sign-in. When sharing policy cannot be confirmed, the documented device opt-out holds.

### WF-10: cloud, export and security boundary — DOC P10

- Dictated audio is cloud processed; service data is encrypted in transit/at rest. This is not strict end-to-end encryption because servers process audio. Wispr manages keys; customer-managed keys are not supported.
- Third-party AI providers are contractually prohibited from training on customer data regardless of improvement preference, according to the overview. This does not identify the providers/models used per request.
- Service processing/storage is described as US-based. Current subprocessor/security documents live in the Trust Center and may require restricted access.
- Desktop export is asynchronous, uses a ZIP up to **2 GB**, and remains available for **30 days**. It covers retained records; deleted/unretained dictations are excluded.
- Dictionaries/snippets have separate storage/sync semantics. Enterprise identity/compliance features are adjacent scope; audit coverage should not be generalized to later meeting products. No independent security/compliance verification was performed here.

## Product interpretation for Rota — INFERENCE, not competitor internals

| Finding | Implication for our Windows implementation | Evidence needed before claiming success |
|---|---|---|
| WF-01 | Preserve output and clipboard ownership; make copy/paste recovery available at the failure point | Real Word, browser, messaging, terminal, elevated-app and remote-viewer tests, including newer clipboard data |
| WF-02/03 | Session transitions, cancellation, retained audio and restart must agree | Hung inference, late results, restart, cancellation and repeated activation tests; physical capture/shutdown tests separately |
| WF-04 | Context requires structured cursor/selection data, app/site identity and privacy filtering | Windows field-specific readback and exclusion tests; slow-reader deadline tests |
| WF-05/06 | Preserve raw words and make cleanup reversible; evaluate meaningful corrections | Shared speech corpus, human intent review and raw/final scores separately |
| WF-07 | Activation must feel predictable under rapid gestures and competing shortcuts | Physical keyboard/mouse tests, early release, overlapping modifiers and cancel |
| WF-08 | Expansion needs boundary/precedence/format contracts, not just fuzzy substitution | Trigger corpus, repeated expansions and supported rich-text destination tests |
| WF-09/10 | Explain audio/text destinations, retention and deletion independently | Rota provider-route verification and actual local deletion/retention behavior |

**ROTA:** Part 1 and Part 2 source changes are recorded in L03/L04. The original L02 matrix is a dated baseline, not the current implementation checklist. Part 2 saves after capture stops and recovers committed chunks; it does not yet protect a crash during capture. The next critical batch is safe bounded cancellation/cleanup of blocking inference. Check its own checkpoint for completion and test evidence.

Do not copy a published behavior merely because it exists: destructive reset, clipboard-format exclusions, platform limitations or confusing failure notices are constraints to understand, not required defects to reproduce. Our benchmark is usable output and dependable recovery under equivalent Windows tasks.

## Unanswered minute details and evidence required

| Question | Current status | Narrow next evidence action, only when needed |
|---|---|---|
| What exact ASR/rewrite model and vendor chain runs per request? | UNKNOWN; cloud processing documented, private routing absent | Public vendor disclosure or explicitly authorized runtime evidence; never infer from SDK strings |
| Is upload streaming, batched, or hybrid? What packet/chunk cadence? | UNKNOWN; packaged recorder worklet insufficient | Focused retained module trace, then authorized passive runtime observation if required |
| What VAD/endpointing, gain handling, sample rates and resampling are used? | UNKNOWN | Focused audio module evidence plus runtime corroboration |
| Which inference stage is local and which is remote? | Partially documented; cursor formatting local, audio cloud | Trace a named unresolved stage; do not generalize local formatting to ASR |
| Are their capture workers process-isolated, and how are hung tasks killed? | UNKNOWN | Focused lifecycle/process observation; P02 only proves documented user-facing gates |
| Does static code prove IPC/security policies run on every path? | UNKNOWN | Trace enforcement and reachable runtime paths; asset presence is insufficient |
| Exact Bar geometry, animation, colors, states, focus and DPI behavior? | UNKNOWN in current evidence | Versioned screenshots/runtime states on Windows; no invented pixel-perfect tokens |
| Exact ordinary-dictation hotkey defaults and onboarding gestures? | Not fully recorded here | Official dedicated shortcut documentation or local versioned observation; Command defaults must not substitute |
| WER, intent preservation, cold/warm p50/p95 and resource use? | UNKNOWN; no comparative measurements | L05 shared consented corpus and matched Windows trials |
| Live receipt verification and insertion fallback algorithm? | UNKNOWN internally; user-facing failures documented | Per-app observed insertion/readback including partial output |
| Windows audio playback/extraction, exact history retention settings and migration? | Partially documented, not completely verified | Dedicated Windows sources/runtime test; do not reuse iOS playback evidence |
| How are dictionary corrections learned or Voice Profiles constructed? | UNKNOWN internally | Dedicated official sources and evaluated behavior; threshold alone is insufficient |
| Language selection, code-switching, scripts and per-language style quality? | 100+ historical product claim; quality UNKNOWN | Fresh language documentation and user's actual-language corpus |
| Accessibility, screen readers, reduced motion, multiple monitors/DPI and sleep/wake? | UNKNOWN in competitor evidence | Specific Windows runtime tests, one behavior at a time |
| Current price, free limits, regional access and plan rollout? | Historical India/free claim only | Refresh official pricing for relevant account/region before comparison |

## Reuse and update rules

1. Preserve this dated record. Add a finding ID with source/date/version and explicit evidence label when learning something new. Do not silently upgrade DOC to observed runtime.
2. Before opening REA, name the unanswered question and check A01's retained parent/module evidence. Use the smallest focused view. If the evidence reference is unavailable, record that boundary rather than presenting a new analysis as the old one.
3. For a new installed version, record archive path/hash and compare deliberately. A different hash is not proof of feature change; an old hash does not authenticate unpacked native dependencies.
4. Public docs can be cached here as concise paraphrased findings. Keep exact source links and retrieval dates; refresh changing entitlements/limits before relying on them externally. Do not copy full proprietary pages or implementation code.
5. Store no credentials, account identifiers, private captured text/audio, cookies, URLs with secrets or raw authenticated network captures in this reference.
6. Pair implementation with its checkpoint, review and validation boundary. A synthetic unit test, offscreen Qt render or source smoke is not a live competitor comparison, installer test or proof of receipt in another application.

## Consolidation change log

- **19 Oct 2026:** Created a single lookup document from A01/L01/L02 and checkpoints. Preserved all saved static REA IDs, hashes, mismatch and coverage limitations. Added ten targeted official-source behavior summaries with retrieval/update labels, detailed state/clipboard/context/formatting/snippet constraints, implementation implications and unanswered-evidence actions. No duplicate artifact analysis, competitor execution or private-backend assertion was added.
