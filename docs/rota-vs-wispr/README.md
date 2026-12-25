# Rota vs. Wispr Flow
## Winning the Windows dictation workflow

**Product research and proposed decisions · December 2026**
[Try the interactive design](design.html) · [Paired Windows test sheet](paired-tests.csv)

**The promise to test** — Speak once. Your words land in the right place. If the destination changes, you stay in control.

Start with Windows users who move between a browser, AI chat, email and a code editor. Recruit people who dictate in Indian English and mix English with Hindi, Malayalam or Tamil. This is a proposed first audience. Validate it before narrowing the business.

Measure one thing above all. **Out of 100 intended dictations, how many arrive once in the right place, preserve meaning and need zero edits?** Keep failed, clipboard-only and unverified outcomes in the eligible denominator. Report intentional cancellations and correctly blocked unsafe destinations separately.

### What the evidence changes

The [old comparison](../COMPETITOR_ANALYSIS.md) overstates Flow’s price and understates its reach. [Flow Pro](https://wisprflow.ai/pricing) lists US$15 per person monthly or US$12 monthly billed annually. Free includes a weekly allowance. Prices can vary by region. [Flow](https://wisprflow.ai/) lists Windows, Mac, Linux, iPhone, iPad and Android. [Handy](https://handy.computer/) already offers free open-source local dictation. “Free and open source” alone gives people little reason to switch twice.

The opening is the moment between speaking and seeing the correct draft. Flow’s [first-use instructions](https://docs.wisprflow.ai/articles/6409258247-starting-your-first-dictation) and [paste guide](https://docs.wisprflow.ai/articles/7971211038-fix-text-not-pasting-after-dictation) ask people to focus an editor. That is an opportunity to test. The documentation cannot tell us how often Flow succeeds without a click.

### The Windows baseline

Rota found editors from a focused link in isolated Brave sessions on Google, DuckDuckGo, Google Translate, YouTube, Bing, Wikipedia and ChatGPT. Five sites exposed their writable search or source editor as an autocomplete combo box. The scoped fix checks for writable value and text support. A dropdown such as Wikipedia’s language selector should stay untouched. These tests cover public pages. They leave authenticated apps, customer extensions, privileged windows and unsupported editors unproven.

The next eight runs passed synthetic speech through the processing pipeline. A separate check read all eight sentences back correctly. **Rota itself confirmed six.** In two cases it only knew it sent a paste. The distinction matters for user trust and for measuring success.

| Destination | First run | Repeat | In-app confirmation |
|---|---:|---:|---|
| Wikipedia | 1,174 ms | 1,123 ms | Both |
| ChatGPT web | 661 ms | 566 ms | Repeat only |
| Google Translate | 649 ms | 492 ms | Both |
| Bing | 1,032 ms | 943 ms | Repeat only |

Median **802 ms**. One of eight under 500 ms. Readings span the stop signal through external readback. The first set ran alongside a build. The fastest trial had 1.45 seconds of silence before stopping. The two runs used different sentences. They bypassed the physical shortcut and microphone. No meaningful population p95 or head-to-head ranking can be inferred. The local sources are `build/voice-lab/real-speech.log` and `build/voice-lab/next-speech.log`.

Both cloud speech models matched five of six synthetic phrases after case and punctuation normalization. Both missed “Rota.” A relevant glossary gave nine of nine word matches on an expanded sample, including a genuine Xbox reference. This is a promising regression check. Human accent and noise testing remain essential. Avoid a global replacement of “Xbox” with “text box.”

A [competitor-authored macOS test](https://github.com/tornikegomareli/talkify-latency-bench) reports 587 ms median for Flow over 20 trials. Platform, phrase, setup and timing definitions differ. Do not subtract it from 802 ms or advertise a ranking. Flow’s [typing-speed comparison](https://wisprflow.ai/) measures another quantity again.

### Where to compete

| Area | Baseline | Rota decision | Proposed proof |
|---|---|---|---|
| Destination | [Flow documents manual focus and recovery](https://docs.wisprflow.ai/articles/7971211038-fix-text-not-pasting-after-dictation). | Prefer the focused writable field, then a sole safe editor within the active document. Offer a keyboard picker for ambiguity. Recheck window, document and field before delivery. | At least 99% verified on eligible cases. Zero wrong-field, password, duplicate or spontaneous restart incidents in the release suite. |
| Clipboard and recovery | [Flow already has retry and repaste](https://docs.wisprflow.ai/articles/2503460374). | Distinguish verified, unverified and held drafts. Never replay an uncertain paste automatically. Preserve rich clipboard contents where possible and respect a newer copy. | Test clipboard text, HTML, images and file lists. Every blocked item remains recoverable within the selected retention policy. |
| Responsiveness | No paired Windows latency result yet. | Start capture after the security check. Measure first audio buffer. Overlap speech and cleanup. Queue the next utterance independently while preserving order and destination. | Warm stop-to-stable median under 500 ms, p95 under 1 s. First audio p95 under 150 ms. Report cold starts and end-of-speech delay separately. |
| Speech accuracy | [Flow uses surrounding context](https://docs.wisprflow.ai/articles/4678293671-feature-context-awareness). | Add explicit per-project vocabulary, user-approved corrections and an optional second model for difficult names. Keep a way to forget a learned term. | Score raw word errors separately from exact names, dates, amounts, negations and identifiers. Block releases with new critical substitutions. |
| Cleanup | [Flow demonstrates repetitions and self-corrections](https://wisprflow.ai/). | Separate heard and edited versions. Format enumerated items as lists. Preserve prose, quoted text and changes of mind. | Blind preference of at least 60% including ties in the denominator. No invented items or changed commitments in the release suite. |
| Multilingual | [Flow covers over 100 languages and documents mixed-language limits](https://docs.wisprflow.ai/articles/4048537120). | Start with English and three Indian-language pairs. Allow preferred script or transliteration. Preserve embedded English product names. | Report by speaker, pair, script and noise level. Claim only tested improvements. |
| Developers | Vocabulary and context are expected. | Preserve file paths, flags, identifiers and questions literally. Never answer a dictated question or execute commands. | Test VS Code, Cursor, Codex, ChatGPT and terminals. Require explicit action for risky destinations. |
| Design | [Flow already supports hiding and docking](https://docs.wisprflow.ai/articles/1790396454-move-and-dock-the-flow-bar-on-desktop). | Hide at rest. Show the destination and a compact waveform while listening. Reserve the checkmark for confirmed insertion. | At least 90% of testers insert within 60 seconds after setup. Test Narrator, keyboard, reduced motion, high contrast and 100–200% scaling. |
| Privacy | [Flow processes speech in the cloud](https://docs.wisprflow.ai/articles/3467817258-security-and-compliance-faq). Desktop context defaults on. | Enforce per-app local-only, cloud-assisted or disabled policies, including warmups and retries. Disclose early requests before setup. Protect saved audio with user-bound encryption and expiry. | Block all outbound traffic while logging attempted connections. Verify local dictation, deletion, crash recovery and opt-out. |
| Installation | Rota has experienced shortcut, icon and readiness failures. | Signed installer, model integrity checks, rollback, portable settings, microphone tests and a content-free diagnostics export. | Fresh install, upgrade, headset changes, suspend and resume on standard-user Windows accounts. Preserve dictionary, shortcut and icon. |
| Pricing | [Free and paid Flow tiers](https://wisprflow.ai/pricing) compete with other local apps. | Keep unlimited local usage and user-supplied keys. Test optional hosted usage with a visible cost ceiling. | Track total ASR, cleanup, speculative calls, retries, hosting and support cost per successful 1,000 words. Test local willingness to pay before pricing. |
| Teams and ecosystem | [Flow offers meeting notes, connectors, shared vocabulary, MCP and admin controls](https://wisprflow.ai/pricing). | Validate a shared glossary with a small team. Qualify Mac and Linux on real hardware. Validate demand before mobile keyboards or a separate meeting product. | Require repeat team use and a buyer before adding administration. Publish platform-specific evidence. Avoid unsupported compliance claims. |

### Design direction

[The concept](design.html) uses local fictional examples. Open the four states and try the recovery choices. It does not record audio, interact with other apps or change settings.

1. **First run.** Check the microphone, show the exact shortcut and let the user dictate into a real empty draft of their choice. Verify delivery and let them remove the test. Explain when audio or a partial draft goes to a provider. Keep the first session usable without an account on the local path.
2. **During work.** Keep the idle screen clear. Tap Left Alt to start or finish. Preserve Alt+Tab. A quiet waveform sits away from the caret on the same monitor. Offer optional sound and a reduced-motion meter. A delayed operation explains the stage without covering the words.
3. **After speaking.** A check means verified. An unverified result says “Check the field” and never triggers automatic replay. An ambiguous destination offers explicit choices, a copy action and Escape. A protected field cancels capture with no field contents exposed.
4. **When a word is wrong.** Show what the recognizer heard beside the cleaned result, highlight changed names and offer a scoped spelling correction. Make it reversible. Do not silently change the previous destination.
5. **Home and settings.** Replace the repeated practice controls in [Home](../../desktop/ui/pages/home_page.py) with a last-result view after onboarding. Keep timing details tucked away. Group settings around shortcut, audio, writing, apps and privacy. Use system typography, readable native window controls, 4.5:1 text contrast and 3:1 control contrast. Test with 12 first-time users in randomized order and measure completion, time, wrong clicks, recovery and preference.

### Proposed execution order

**Weeks 1–2 · Delivery.** In [injector](../../desktop/injection/injector.py) and [pipeline](../../desktop/app/processing_pipeline_mixin.py), keep attempted and confirmed separate through history, the pill and metrics. Verify selection-aware before/after changes, including repeated text. Bound asynchronous readback without resending input. Record only timing and outcome codes. Add browser rerender, cancellation, focus-loss and rich clipboard tests.

**Weeks 3–4 · Speed and accuracy.** Instrument first non-empty buffer, speech end, stop, ASR, cleanup and readback. Run the paired tests below. Inspect [live cleanup](../../desktop/ai/live_cleanup.py) hit rate, extra requests and time saved. Use a preview only where compatible with the final speech. Benchmark model changes by cohort before switching. Keep Python unless profiling identifies a specific bottleneck worth replacing.

**Weeks 5–6 · Design and privacy.** Pilot the recovery and correction flows. Verify that the [recovery journal](../../desktop/services/dictation_recovery.py) follows the user’s policy. Ship a real offline test and a private per-app policy before making privacy promises. Give the website an interactive “try your own sentence” example and a public compatibility table with versions, sample counts, failures and test dates.

**After the Windows gates.** Pilot shared vocabulary, monitor seven-day repeat use and ask switching users why they returned to their old tool. Build a new platform or meeting feature only with demonstrated demand. The six-week schedule is a proposal, not an estimate of guaranteed delivery.

### Fair head-to-head protocol

- Use the same PC, microphone, room, OS build, app versions, locale and network. Record versions. Test default settings separately from matched personalized settings. Randomize which product goes first, run one listener at a time and keep training examples separate from the evaluation set.
- Recruit 20 consenting speakers with 15 unique utterances each. Include different accents, names, corrections, lists, background noise, soft speech, mixed language, amounts, dates, negation and technical phrases. Pair the same audio across products using controlled replay. Validate with a separate live physical-keyboard cohort. Do not upload private captures without consent.
- Use fixed 0, 250 and 750 ms pauses. Report cold, warm, network loss and offline runs separately. Count last audible sound to stable text and stop to stable text. Require 350 ms of unchanged text for confirmation and backdate to its first appearance. Report missing results and timeouts alongside successful-only latency percentiles.
- Run a separate delivery suite of at least 300 eligible attempts per product across real websites and native apps. Separate click-first and no-click results. Add at least 100 safety cases including two editable fields, password, tab change, minimized window, stale UI, manual copy, held modifiers and cancel. No real submissions. Verify exact insertion and the surrounding draft, then restore test state.
- Blind two reviewers to the product. Score verbatim word error, critical facts and acceptable-without-edit separately. Adjudicate disagreements. Report paired differences with 95% confidence intervals resampled by speaker. Report individual app failures. If a confidence interval crosses zero, mark the comparison inconclusive.
- **Decision rule.** Claim a Windows advantage only when the paired interval favors Rota on correct no-edit delivery, safety gates pass and speed is competitive. A win on one task never establishes universal superiority. Publish unfavorable results alongside gains.

### Evidence boundaries

Three independent research tracks covered product, design and technical validation. This report combines vendor documentation, a third-party benchmark and local source and test records. Vendor pages describe features, not measured reliability. The design is an original proposal based on documented interaction patterns. No private user drafts were used. No production code, account or release was changed for this research.
