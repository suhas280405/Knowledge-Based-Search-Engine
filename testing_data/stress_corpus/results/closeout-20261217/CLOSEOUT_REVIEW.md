# Backend closeout review — 2026-12-17

Scope: fictional Northstar 200-block DOCX, local retrieval first, followed by a
small final application check. No resume or other personal document was used.

## Did each change improve the system?

| Change | Baseline | Observed result | Decision |
| --- | --- | --- | --- |
| Prune weak same-document passages that add no new informative question terms | Ten questions selected 18 passages / 15,071 characters | 13 passages / 10,657 characters; all required fact checks retained | Keep: 29.3% less selected text with preserved benchmark evidence. This does not demonstrate higher answer accuracy; original final answers already passed. |
| Do not let generic words alone rescue weak matches | Revenue question selected unrelated Sales Enablement text | No selected passage; application refused locally without a provider request | Keep; do not require empty retrieval for every unanswerable question. |
| Preserve other files and same-location context | A novelty rule could suppress a conflicting file or split table | Cross-file conflicting-policy regression passed; both approval table chunks retained | Keep the protection. This is a targeted check, not a multi-document evaluation. |
| Bounded Gemini transport retries | GAPIC had a separate retry loop beyond application pacing/budget | Disable retry at the SDK client boundary; final live run had zero retries | Keep. Passing retry=None only to LangChain is insufficient because this installed adapter filters it out. |
| Metadata-only provider accounting | Previous traces counted logical model invocations only | Final app recorded eight actual transport sends, separated into answers and audits | Keep: usage and repair costs are observable without storing prompts, evidence or keys in usage logs. |
| Existing answer/citation guards | Prior Groq unsupported draft and uncited paragraphs | Offline guard regressions retained; final targeted Groq answer had valid source targets and supported core facts | Retain. These heuristics and same-provider auditing do not guarantee every claim is supported. |

Chunk size, overlap, top-k, distance threshold and context budget were unchanged.
The new pruning acts on weak additions after a strong same-document match. It
does not prune another file on the basis that its terms appeared in the first.
PDF selection behavior was not changed.

## Local evidence

- Fresh baseline: `D:/Knowledge-Based-Search-Engine/testing_data/stress_corpus/results/evidence-20261216T192108Z-200-local/trace.json`.
- Fresh after-change ingestion: `D:/Knowledge-Based-Search-Engine/testing_data/stress_corpus/results/evidence-20261216T192629Z-200-local/trace.json`.
- Both ingestions produced 392 finite normalized 384-dimensional vectors.
- Ten-question before/after text and section counts: `D:/Knowledge-Based-Search-Engine/testing_data/stress_corpus/results/closeout-20261217/retrieval_comparison.csv`.
- Broader local-only 60-question captured candidates and baseline selections: `D:/Knowledge-Based-Search-Engine/testing_data/stress_corpus/results/closeout-20261217/baseline-60.json`.
- Replay using identical candidates: `D:/Knowledge-Based-Search-Engine/testing_data/stress_corpus/results/closeout-20261217/after-60.json`.
- The 60-question bank selected 150 passages before and 133 after. All reference
  support sections remained present, with no new missing section. Section
  coverage is coarse; the ten focused questions additionally checked required
  fact phrases and their selected policy sections.

| Focused question | Before | After | Required evidence review |
| --- | --- | --- | --- |
| Q001 backup retention | SEC-01, SEC-03 | SEC-01 | 35 days retained; unrelated access review removed |
| Q033 comparison | DATA-01, SEC-01 | Same | Both 14 and 35 days retained |
| Q035 incident target and approval | OPS-01, SEC-02 | Same | Both 10 minutes and incident commander retained |
| Q032 contractor requirement | HR-02, HR-01, SEC-02 | HR-02, HR-01 | Checklist and mandatory training retained |
| Boundary purchase approvals | Two FIN-02 chunks | Same | Header and threshold rows retained |
| Q050 effective date | FIN-01 | Same | June travel / INR 5000 rule retained |
| Q057 similar error codes | OPS-02 | Same | PAY-0428/PAY-0427 distinction retained |
| Q052 international cap | FIN-01 | Same | Domestic exclusion retained; international amount remains unspecified |
| Q054 revenue | UNIT-045 | None | No revenue evidence; local refusal is appropriate |
| Partial backup and revenue | SEC-01, DATA-01, SEC-03 | SEC-01 | Supported backup fact retained; revenue missing |

Some noise remains in the broader bank, for example Q004 and Q011. Tightening
further solely to clean this fixture risks losing semantic supporting evidence.
No further filter tuning was justified for closeout.

## Final application flow

Exact rendered answers and evidence, workspace checks and transport events:
`D:/Knowledge-Based-Search-Engine/testing_data/stress_corpus/results/closeout-20261217/final-app-flow.json`.
The manually reviewed sheet with exact answer text is
`D:/Knowledge-Based-Search-Engine/testing_data/stress_corpus/results/closeout-20261217/app_question_review.csv`.

This used a newly started isolated mounted FastAPI/Gradio application and a
fresh DOCX upload. Upload reported Ready to search with 392 passages. It exercised
the Gradio callbacks over HTTP, not a visual browser acceptance test. Production
code included the final retrieval, citation and transport changes. The isolated
run disabled transport retries to bound API use; production configuration was
not changed. The helper server was stopped afterward.

| Question / provider | Actual outcome | Manual review |
| --- | --- | --- |
| Q033 / Gemini | Backups 35 days [S2]; exports 14 days [S1], with export/source-record distinction | Required answer, evidence and citation targets pass |
| Q052 / Gemini | International cap is unspecified; cites the domestic exclusion [S1] | Pass; no invented amount or claim that no international cap exists |
| Q054 / Gemini selected in GUI | Exact insufficient-information response, no citations | Pass; generated locally with no provider call |
| Partial / Gemini | Backups 35 days [S1]; 2025 company revenue unspecified | Pass; supported part answered and missing part identified |
| Q032 / Groq | Checklist alone insufficient; training before activation; cites HR-02 and HR-01 [S1] [S2] | Core answer and citations pass. It also mentions the supported 90-day renewal schedule; the concluding parenthesis is unnecessarily broad and should not be read as requiring renewal before initial activation. Wording caveat retained. |

Empty workspace and newly created workspace both displayed Add documents first.
The new workspace could not search the earlier upload. All rendered answer
citation links pointed to source targets present in the displayed evidence.

Observed transport sends: **six Gemini and two Groq**, all HTTP 200. Each provider
used one answer and one audit per live question; no citation repairs or retries
were needed. The revenue-only question and workspace checks made no provider
calls. The four Google question submissions therefore comprised three live
questions and one local refusal; Groq received one live question.

One preparation run was intentionally stopped before any provider calls to fix
the SDK retry boundary. Its zero-call record is preserved at
`D:/Knowledge-Based-Search-Engine/testing_data/stress_corpus/results/closeout-20261217/aborted-before-provider-calls.json`.

## Offline acceptance and remaining limits

Final offline gate passed: **141 unit tests**, environment and dependency checks,
and all six offline fixtures (manager, hours, multi, missing, off_topic, injection).
The unit suite took 170.298 seconds. Full local log:
`D:/Knowledge-Based-Search-Engine/tmp/backend-closeout-core.log`.
The earlier in-progress gate failure is retained at
`D:/Knowledge-Based-Search-Engine/tmp/backend-closeout-initial-core.log`;
the final rerun includes the cross-file retention protection and passed.
`git diff --check` also passed (line-ending notices only).

Provider quota/rate/auth/citation/audit errors are tested offline through the QA
HTTP route and GUI presentation. These are simulated failures, not paid live
failure injections. A successful current provider call does not prove future
quota availability.

**Closeout decision: this benchmark is complete and frontend work can proceed.**
It does not verify physical 200-page PDF handling, scanned OCR,
arbitrary-document accuracy, a varied multi-document collection, hosting or load.
Visual desktop/mobile acceptance belongs to the frontend phase. Unusual
paraphrases, same-document conflicts and other supporting evidence can still
challenge the heuristic selector. Source citations and same-provider audits
remain useful checks rather than a guarantee of entailment.
