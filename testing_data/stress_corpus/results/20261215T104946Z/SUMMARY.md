# 10-block DOCX evaluation — 15 December 2026

Decision: do not advance to larger documents yet. Extraction and retrieval passed
this small controlled corpus, but live answer delivery did not pass the full set.

Later correction: the original section-coverage and keyword checks overstated
retrieval completeness. Q035 retrieved an emergency-access heading without the
approval rule; "incident commander" appeared only in the unrelated P1-update
passage. The later section-chunking fix and the new run under
`../20261215T112657Z/` address that gap. Do not interpret the original 55/55 section
coverage as 55/55 fact-complete retrieval.

## Method

Only `northstar_010_blocks.docx` was uploaded; the answer key was never indexed.
All 60 reference questions were sent to Gemini (`gemini-3.5-flash-lite`) and Groq
(`openai/gpt-oss-20b`) through the real mounted application's authenticated personal
workspace API. Both providers ran concurrently for each question, with at most two
requests in flight and no deliberate pause between questions. SDK retries remained
at the application default of one. No harness retries replaced failed results.

The test ran its own mounted server, storage and sessions; the user's running app
was not restarted or modified. The evaluation workspace reserved 240 provider
attempts for 120 requests, versus the production default of 40. That allowance
does not increase provider account rate or token limits. Two extra Gradio callback
checks used a separate workspace. There was no visual browser automation in this
run; the real `/ask` Gradio callback was exercised through gradio_client.

Offline retrieval used the same document processor, cached embeddings, Chroma and
selection algorithm in a separate index. The mounted API independently created
the same 61 chunks. Generation was live, not mock. No Ragas/LLM judge was used.
Returned answers were reviewed against reference facts and selected evidence.

## Extraction and retrieval

- Offline indexing: 5.327 seconds; mounted upload/indexing: 2.898 seconds. These are
  single local observations, not capacity or cold-start benchmarks.
- 61 chunks; 61 by 384 embedding matrix, all finite and approximately unit norm.
- All 55 answerable questions retrieved their expected support sections both
  before filtering and in final selected context.
- Curated checks of expected fact fragments in the selected passages passed for
  all 55 answerable questions. Section coverage by itself is not fact completeness.
- The approval table was extracted. The exact INR 100000 threshold was correctly
  answered in the separate paced replay.
- All five unanswerable questions still retrieved some plausible context. This
  shows why a distance threshold alone cannot determine answerability.

## Main batch: 120 requests

| Outcome | Gemini | Groq |
| --- | ---: | ---: |
| Reference questions attempted | 60 | 60 |
| HTTP 200 results returned | 33 | 22 |
| Returned results matching reference facts | 33 | 21 |
| Returned results with unsupported conclusions | 0 | 1 |
| Requests failing with HTTP 503 | 27 | 38 |

Gemini failures: 26 generic generation errors, one citation-validation rejection
(Q014, contractor training renewal). The generic wrapper discards the upstream
error category, so those 26 cannot be definitively labeled quota errors from this
record. There were successful requests before and after the failure burst.

All 38 Groq failures explicitly reported rate limiting. They are unavailable
answers, not evidence of failed retrieval and not counted as correct answers.

| Category | Cases | Gemini HTTP 200 | Groq HTTP 200 |
| --- | ---: | ---: | ---: |
| Direct lookup | 20 | 16 | 12 |
| Paraphrase | 10 | 1 | 3 |
| Cross-section | 10 | 0 | 2 |
| Numeric/table | 5 | 3 | 1 |
| Policy version | 5 | 5 | 1 |
| Unanswerable | 5 | 5 | 1 |
| Exact identifier | 5 | 3 | 2 |

There is insufficient generated-answer coverage to call every category passed,
even though retrieval succeeded. In particular, Gemini's ten cross-section batch
requests all failed at generation; two cross-section replays are only a sample.

## Specific correctness failure

Q052 asks: "What is the international lodging reimbursement cap?"

The evidence says the two domestic caps do not apply internationally; it gives no
international cap. Gemini correctly stated that no international cap is mentioned.
Groq concluded that there is no international cap, which is unsupported. Its source
label was valid, so the current citation validator accepted it. Valid citation IDs
do not establish that every claim is entailed by the cited passage.

In the six-question paced replay, both providers returned all six answers without
transport/generation errors. The other five questions were correct for both.
Q052 changed behavior: Groq correctly qualified the answer as no *specified* cap,
while Gemini asserted that neither the domestic cap "nor any other cap" applies
internationally. That broader assertion is unsupported. The replay therefore had
five correct answers out of six for Gemini and six out of six for Groq; it does
not erase the opposite behavior observed in the original batch. The failure is
intermittent and affects both providers, not just Groq.

The four other Gemini unanswerable results used the expected refusal. Q052's
semantic refusal was accepted in review even though it did not use the exact
canonical refusal string. Groq's other four unanswerable cases were rate-limited,
so they are not scored as correct refusals.

## Mounted UI callbacks

The fresh Gradio workspace successfully uploaded/indexed the DOCX. On the first
reference question, Groq displayed a cited answer containing 35 days. Gemini
displayed Answer unavailable after an API 503. The callback path is functioning;
the UI's generic failure text does not expose the underlying provider category.

## Evidence and next steps

`report.json` preserves candidates, selected passages, API responses, timings,
configuration and callback outputs. `assessment.csv` and `assessment.json` contain
the 120 per-provider batch assessments. `paced_replay.json` records a separate
six-question provider replay with the original selected passages and pauses of at
least 20 seconds between question pairs. It is not another end-to-end API test and
does not overwrite batch failures.

Before increasing document size:

1. Add provider-specific pacing/backoff and retain safe structured upstream error
   categories and retry-after information. Do not hide the distinction between
   rate limits, connectivity and citation rejection.
2. Add a regression for Q052: missing policy information must not become an
   assertion that no policy exists. Check answer claims as well as citation IDs.
3. Address intermittent citation-format omissions with a bounded, observable
   validation/repair policy that does not silently accept unsupported output.
4. Rerun all 60 questions per provider at a controlled request rate, review all
   categories, and then decide whether the 50-block document is ready to test.

No application correctness fixes were applied as part of this evaluation. The
runner now supports `--interval-seconds 20` for a separately recorded paced run.
