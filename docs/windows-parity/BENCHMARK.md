# Dictation evaluation protocol

The scorer consumes recorded observations. It does not record audio, call APIs,
simulate measurements, or establish parity with another product.

Run from the repository root with Python 3.10 or later; no packages are needed:

```powershell
python scripts/score_dictation_benchmark.py path/to/recorded-evaluations.jsonl > path/to/report.json
```

## Capture a corpus

Use consented audio and avoid private credentials/messages. Keep recordings and
transcripts outside version control unless explicitly cleared for publication.
Predefine the same corpus, machine, microphone, network, app versions and
provider/model settings for each comparison. Record actual routed models and
fallbacks, not just the preferred provider. Use unique row IDs for each attempt;
retries and failures must remain in the dataset.

Include short messages, longer paragraphs, names and technical vocabulary,
numbers/dates, corrections/negation, dictated punctuation, lists, pauses, quiet
speech/noise, accents/languages relevant to users, and silent audio. Include
plain text, browser forms, rich editors, terminals, and failed/changed targets.
Run repeated attempts and report the sample count. Keep warm/cold starts and
network failures separable using distinct provider labels or separate files.

Human transcribers create the reference before inspecting model output. For
rewrite evaluations, use the intended final words as the reference and keep the
literal spoken transcript separately in your corpus metadata. Those references
answer different questions: report results separately rather than mixing them.
Have a reviewer explicitly judge whether the final output preserved intent,
especially negation, entities, numbers and requested edits. A low word-error rate
does not establish intent preservation; a valid paraphrase can have high WER.

Measure `stop_to_paste_ms` from the monotonic stop request to completion of the
paste attempt on the same clock. It is not confirmed text-receipt latency.
Mark `receipt_confirmed=true` only when a human or application-specific readback
actually sees the expected output in the target. `null` means unverified, and
`false` means an observed failed receipt. An injection method returning success
only proves an attempt; it does not justify `receipt_confirmed=true`.

## JSONL schema

One JSON object per line. These are field definitions, not measured samples:

| Field | Required value |
|---|---|
| `id` | Unique nonempty attempt ID |
| `app` | Nonempty target app/version label |
| `provider` | Nonempty actual ASR + rewrite provider/model route label |
| `reference` | Human reference text; empty permitted for silence |
| `raw` | Actual ASR output; empty for missing output |
| `final` | Actual final rewrite output; empty for missing output |
| `stop_to_paste_ms` | Nonnegative finite number, or `null` when unmeasured/no attempt |
| `delivery_attempted` | Boolean, actual paste/internal insertion attempt occurred |
| `receipt_confirmed` | `true`, `false`, or `null` as defined above |
| `failure` | Boolean, observed operation failure under the predefined test criteria |
| `intent_verdict` | Human `pass`, `fail`, or `not_reviewed` |

Optional metadata is preserved in the source but not scored. Useful fields are
recording ID, device, language, audio duration, trial order, app version, model
route, reviewer and failure stage. For reproducibility, define failure criteria
before running: for example capture/transcription failure, lost output, or
observed wrong-target/paste failure. Do not classify an unknown receipt as a
confirmed failure. Human intent failure is reported separately from operational
failure, so neither is inferred from edit distance.

## Score definitions and limits

- WER is word Levenshtein distance divided by reference word count, pooled across
  the corpus (not the average of per-session WER). Case is folded, punctuation
  ignored, internal apostrophes retained. WER can exceed 1 due to insertions.
- Empty references are excluded from WER, with their raw/final inserted-word
  counts reported separately. No reference words means `null` WER, not zero.
- p50/p95 use nearest rank on measured attempt latencies. Missing measurements
  are excluded and sample counts shown; failures without an attempt must not
  improve the interpretation of latency. Report failure rate alongside latency.
- Delivery attempts, confirmed receipts, failed receipts and unknown receipts
  have separate counts. Failure rate is observed `failure=true` rows divided by
  all attempts, including those that never reached paste.
- Intent failure rate uses only human-reviewed rows. Unreviewed data produces
  `null`, not a guessed pass. The CLI never infers intent from text similarity.
- Reports include overall and `(app, provider)` groups. Small groups have noisy
  p95 values; do not treat a handful of trials as a performance guarantee.

No measured benchmark results are included in this document. Unit-test timings
and strings are synthetic fixtures and must not be cited as product performance.
