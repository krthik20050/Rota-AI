# Rota dictation quality audit — 18 October 2026

## Conclusion

The inspected source does not establish a fundamental Python/PySide6 limitation. It establishes avoidable pipeline work, inconsistent model routing, incorrect timing, a per-app configuration ordering bug, and a UI that asks users to manage implementation details. A framework migration would leave those problems intact.

Scope: current desktop source, fresh offscreen Qt renders with isolated synthetic data, existing tests/workflows, and Wispr's official documentation. No live microphone/provider comparison, installed-app interaction benchmark, or private Wispr implementation inspection was performed. Performance consequences below are inferences from execution order, not measured latency claims. Application source was not modified.

## Actual architecture

The provider is Groq (hosting Whisper), not xAI Grok. Groq is optional: local Whisper is supported. Rewriting can use Gemini, Groq-hosted models, or Ollama; raw and prompt contexts can bypass rewriting.

The current path is more complex than audio -> Groq -> Gemini -> text:

1. Capture audio and active-app/field information.
2. Decode partial local audio when live feedback is enabled and periodically transcribe buffered segments.
3. On stop, transcribe remaining buffered audio.
4. Transcribe the whole recording again for better context.
5. Rewrite when applicable, potentially with another structural pass.
6. Expand snippets, save transcript, restore/focus destination and send paste input.

## Findings

| Priority | Observation | Source | Implication |
|---|---|---|---|
| P1 | Partial/segment ASR, final tail ASR, then full-recording ASR | `desktop/app/processor_thread.py:101,249,291,304` | Duplicate work persists after stop, including short utterances. Full context was added to address fragment quality; simply deleting it may regress accuracy. Choose one deliberate finalization policy and evaluate it. |
| P1 | Local partial decoding can run even when cloud transcription is available | `desktop/app/processor_thread.py:105`; `desktop/audio/transcriber.py:158,312` | Local model initialization and CPU decoding can delay the shared worker. Cloud mode should not accidentally depend on local inference for preview. |
| P1 | Successful cleanup rotates through Flash, Lite, Pro and Groq models | `desktop/ai/ai_processor.py:464-534` | Output and timing can vary without any provider failure. Use a stable evaluated primary and bounded failure-only fallback. |
| P1 | Per-app settings are applied in completion handler after rewriting | `desktop/app/processing_pipeline_mixin.py:308-317`; `desktop/app/processor_thread.py:369` | Current dictation cannot benefit; mutable settings can affect later sessions. Snapshot effective settings before processing. |
| P1 | ASR timer begins while recording is still consumed | `desktop/app/processor_thread.py:165,208,334`; `desktop/telemetry/latency_tracker.py:29` | Reported processing latency includes speaking time. It is unsuitable for measuring release-to-text delay. Rolling averages also hide tail delays. |
| P1 | Paste success means input events were sent | `desktop/injection/injector.py:253-278`; `desktop/app/processing_pipeline_mixin.py:446` | UI says Inserted without proving the target received text. Verify supported targets where feasible; distinguish attempted from confirmed delivery and provide direct recovery elsewhere. |
| P2 | Context reader returns up to 500 characters, not before/selection/after-cursor structure; returns empty off Windows | `desktop/injection/field_reader.py:39-120` | Mid-sentence and selection-aware formatting is under-informed. UIA Name fallback can supply a label instead of content. |
| P2 | Auto-learning compares latest injection with newly focused field without binding to the original field | `desktop/ai/auto_improvement.py:84-145`; `desktop/app/hotkey_mixin.py:233` | Unrelated edits can be mistaken for corrections. Bind feedback to field/session and learn from confirmed edits. |
| P2 | Multiple serial network fallbacks; cancellation can forcibly terminate worker | `desktop/ai/ai_processor.py:393,497,567,613`; `desktop/app/recording_state_mixin.py:135-141` | Individual request timeouts do not provide a predictable whole-operation deadline. Cancellation safety needs targeted testing. |
| P2 | Fixed RMS speech threshold; English local fallback; full audio retention | `desktop/app/processor_thread.py:54,178,224,306`; `desktop/audio/transcriber.py:332` | Quiet speech, multilingual fallback, and long recordings need dedicated evaluation. These are risks, not observed user failures in this audit. |

## Design diagnosis

Fresh renders: `build/audit-20261018-ui/`. They exercise real Qt widgets against synthetic config/history, without controller-driven readiness or live dictation. The displayed Checking readiness state is a render-fixture state, not proof that startup hangs.

Home stacks a slogan, explanation, readiness, another slogan, shortcut, numbered instructions, two actions, another explanation and a practice field before recent results (`desktop/ui/pages/home_page.py:35-95`). The Start dictation action focuses the internal practice box (`:112-115`) despite the surrounding at-your-cursor promise. Name it Try dictation here and separate first-use teaching from returning-user Home.

Settings exposes model size, beam/greedy quality and CPU threads in ordinary dictation settings (`desktop/ui/pages/_settings_sections.py:95-139`). These are valuable advanced controls but should not define a normal user's path. First show microphone, shortcut, actual provider readiness and a plain-language processing choice.

Recovery should end with immediately usable text. Saved — open Hub is a detour at the most important moment. Preserve history but add direct Copy/retry recovery where safe.

The restrained palette, system font, labeled navigation, reduced-motion support and compact Bar are useful foundations. The main weakness is hierarchy and interaction coherence, not lack of decorative effects. Most non-color design tokens are not consumed centrally, and readiness is derived from English status strings (`main_window.py:481`; `home_page.py:116`), making polish harder to maintain.

Independent design assessment: 26/40 heuristic quality, a subjective source/screenshot assessment rather than a user-study result. The deterministic web detector is inapplicable to native Qt.

## What Wispr documentation establishes

- [Context Awareness](https://docs.wisprflow.ai/articles/4678293671-Context-Awareness): website recognition, cursor-relative formatting, visible names and context, plus app-specific exclusions and limits. This is evidence of product behavior documentation, not disclosure of its model architecture.
- [Paste recovery](https://docs.wisprflow.ai/articles/7971211038-Fix-text-not-pasting-after-dictation): dedicated recovery shortcuts and different clipboard timing for slower target applications. Wispr also documents insertion failures; parity does not mean pretending they never occur.
- [India offering](https://wisprflow.ai/india): advertises unlimited dictation free to start, with some additional capabilities in Pro. Competing on free availability alone is therefore insufficient in this market.

## Quality process

There are meaningful Windows unit, packaged-app and installed-app smoke gates. The smoke intentionally uses no speech models and exercises UI lifecycle with synthetic data. This protects packaging and widget ownership; it does not establish speech accuracy, preserved meaning, actual target insertion or perceived delay.

A bounded search of `desktop/tests`, `scripts`, and `.github/workflows` found no explicit WER, golden speech corpus or p95 dictation gate. Existing manual QA documentation already calls out these missing real-device checks. Passing current tests is not evidence of Wispr parity.

## Recommended sequence

1. Correct measurement and session configuration ordering. Record activation-to-capture, stop-to-ASR-final, rewrite, paste attempt, and confirmed receipt when observable. Preserve actual provider/model identity and failure outcomes.
2. Simplify and evaluate the hot path: avoid duplicate short-utterance ASR, remove incidental local preview work in cloud mode, stable cleanup primary, whole-operation deadlines and cooperative cancellation. Preserve meaning and full-context quality.
3. Build a repeatable corpus covering the user's accents/languages, names, numbers, corrections, punctuation and mixed-language speech. Compare raw ASR and final text separately. Measure editing effort, meaning preservation, p50/p95 delay, and per-app insertion/recovery.
4. Prove the core Windows loop across chat, browser forms, document editor, code editor and terminal; include changed focus, clipboard contention, network failure and sleep/wake. Retain cross-platform support without claiming equal real-device evidence.
5. Redesign first-use and daily use around one successful sentence, a quiet Bar and immediate recovery. Keep advanced engine controls accessible but secondary.

Product decision: a bring-your-own-key/local tool and a managed consumer service can share an engine, but their setup promises differ. Wispr-like managed setup would additionally require service-operated credentials, cost controls and availability operations. That is not a Qt choice, and it is not required to repair the present pipeline.

Keep the existing session IDs, stale-result guards, history-before-insertion, clipboard recovery, vocabulary and platform adapters. The project has substantial useful foundations; the next work should make those foundations produce one consistent user journey.
