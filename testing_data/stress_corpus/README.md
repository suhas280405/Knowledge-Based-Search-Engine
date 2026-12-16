# Northstar internal-document benchmark, version 1

All content is fictional and dedicated to the public domain under CC0-1.0.
These are retrieval evaluation fixtures, not real company policies.

## Start testing

Current results, outstanding issues, exact artifact paths and next-agent handoff:
[Backend progress tracker](D:/Knowledge-Based-Search-Engine/BACKEND_PROGRESS_TRACKER.md).

For routine checks, use the ten-question set in `scripts/check_evidence.py`.
From the activated project shell, run `python -B scripts/check_evidence.py`.
It builds a fresh local index of the 10-block DOCX, checks embedding norms
and required phrases. For the absent revenue question, unrelated retrieved text
is recorded as noise; answer correctness requires abstention rather than an
empty retrieval result. Use `--blocks 200` for the 200-block fixture.
Inspect `results/evidence-*-local/passages.csv` for the candidates,
their original distances and the selected labels. Review the facts, dates and
exceptions in the selected passages. Phrase checks alone cannot prove support.

After review, append `--live google` or `--live groq` for one provider per run.
Each run repeats local checks first. It stops on quota or availability errors.
The direct backend test uses normal provider pacing and skips the browser,
HTTP admission limits and user workspace. Up to ten questions can result in
more than ten API calls because of audits, citation repair and retries.
The local trace contains the selected text. Live traces also contain prompts
and replies. Keep these reports limited to the fictional dataset.

For manual testing in the application, follow these steps.

1. Open a fresh application workspace.
2. Choose `northstar_010_blocks.docx`, click **Add documents**, and wait for **Ready to search**.
3. Choose **My documents**. Copy questions from `questions.csv` into the app.
4. Compare the answer and cited passages with the expected facts and support section IDs.
5. Repeat in a fresh workspace for the 50-, 100- and 200-block variants.

Upload only ONE DOCX variant per workspace. Uploading all sizes together duplicates
the same policies and invalidates a controlled size comparison. Never upload
`answer_manifest.json`, `questions.csv` or this README: they contain evaluation
answers or instructions, not evidence for the application.

The 60 questions include 20 direct lookups, 10 paraphrases, 10 cross-section
questions, 5 numeric/table questions, 5 policy-version questions, 5 unanswerable
questions and 5 identifier questions. Answers are fact references, not exact-string
grading requirements. Numeric questions may require arithmetic. An unanswerable
question must produce an evidence-based refusal rather than an invented fact.

## Controlled growth

Each variant contains the same ten core policy sections. Their locations spread
from the start to the end as the document grows. Added material comprises scoped
department procedures with distinct identifiers, processes and review sample
counts. It is generated from templates; this is a controlled synthetic benchmark,
not a substitute for eventual testing on diverse real documents.

The manifest maps stable support section IDs to headings and logical blocks for
each variant. Use section IDs and evidence spans as ground truth when chunking
changes; runtime chunk IDs are not portable between indexes.

## Pagination and scope

There is one explicit page-break block per intended page: 10, 50, 100 or 200.
Physical pagination is UNVERIFIED until rendered in Word/LibreOffice; fonts and
layout engines can create overflow pages. The app's DOCX extractor reads
paragraphs, headings and tables, not physical Word pages. Use this corpus to test
volume, tables, identifiers and cross-section retrieval. Later PDF exports are
needed to test PDF extraction, physical page citations and scanned/OCR inputs.

The original single-page PDF context fix does not apply to these DOCX files.
This corpus contains neither scans nor images, and does not yet test separate
document joins, embedded prompt injection or simultaneous users.

## Rebuild

Run `python scripts/prepare_stress_corpus.py` with python-docx available (already
present in the project environment). The builder performs no provider calls or
uploads, uses fixed content and ZIP timestamps, validates all core facts and page
break counts, and regenerates SHA-256 hashes and section mappings. The answer
manifest records artifact sizes and paragraph character counts; character counts
exclude tables and are not equivalent to the app's extracted-character total.

Creating this corpus does not establish application accuracy or supported scale.
The next step is real extraction/indexing and retrieval evaluation on each size.

## Run the 10-block evaluation

Activate the project environment first so the cached embedding model is available:

```powershell
. .\scripts\Activate-Project.ps1
python -B scripts/evaluate_stress_corpus.py
# Explicitly call both real providers for all 60 reference questions:
python -B scripts/evaluate_stress_corpus.py --live
# Lower request rate (still subject to provider-specific token/account quotas):
python -B scripts/evaluate_stress_corpus.py --live --interval-seconds 20
```

The live run starts and stops its own mounted application with isolated storage.
It uses 720 reserved provider attempts per workspace (120 requests, allowing a
citation retry, an evidence check and one transport retry per call), without
changing the running app's quota. Gemini and
Groq are queried concurrently for each question, with two requests in flight at
most. This batch can hit provider account rate limits; HTTP failures are retained,
not silently retried until a passing answer appears. Two extra Gradio callback
checks use a separate workspace. Reports go under `results/<UTC timestamp>/`;
temporary indexes and service logs remain under project `tmp/`.

Support-section coverage is a coarse retrieval measure. Review the actual selected
passages, returned answers and citations before interpreting it as answer quality.
No Ragas scoring is invoked by this runner. The application's production evidence
audit makes additional calls to the selected provider; final reference grading
remains a separate review.

Provider reliability: calls are paced independently (Google 4 seconds, Groq 12
seconds by default). Rate-limit retries apply a shared provider cooldown. Live
answers require valid citations and an additional evidence audit; rejected drafts
become an explicit insufficient-information response. Invalid audits fail visibly.
The audit is an LLM check, not a proof, and increases latency and provider usage.
Generation admission reserves up to six provider attempts per question at default
retry settings; the production 40-attempt workspace allowance is unchanged.
