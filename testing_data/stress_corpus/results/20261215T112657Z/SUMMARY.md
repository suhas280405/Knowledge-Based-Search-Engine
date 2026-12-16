# Provider reliability fixes and final Gemini rerun

15 December 2026. The final 10-block DOCX run completed all 60 Gemini questions.
Groq is pending until quota resets, as explicitly requested by the user. Larger
documents have not been tested.

## Results

| Final-code result | Gemini | Groq |
| --- | ---: | --- |
| Reference questions attempted | 60 | Pending |
| Successful API responses | 60 | Pending |
| Results matching reference facts | 59 | Pending |
| False refusals | 1 | Pending |
| Unsupported conclusions observed | 0 | Pending |
| Correct handling of unanswerable questions | 5/5 | Pending |
| Request/citation-validation errors | 0 | Pending |

All returned answers were manually reviewed against reference facts and selected
passages. This is a small synthetic benchmark, not proof of general correctness.
No Ragas scoring was used. The application's new evidence audit is an additional
LLM call and can still make mistakes; it is not an independent evaluation score.

Q022, "Who can authorize break-glass production access?", was falsely refused even
though the selected context contains the incident commander's emergency-access
approval rule. This remains an open paraphrase/conservatism issue. It is counted
as a failure, not removed or replaced with a successful retry.

Q052, the missing international lodging cap, now correctly states that the
documents do not specify the cap. It does not assert that no cap exists. The four
other unanswerable questions used the canonical insufficient-information response.

All ten cross-section questions matched the reference facts, including Q035.
Numeric thresholds, arithmetic and policy effective dates also matched. The mounted
Gradio upload and `/ask` callback produced a cited Gemini answer after the API run.

## Changes applied

- Independent provider pacing: Google 4 seconds and Groq 12 seconds between calls,
  configurable in settings. Bounded retries apply a shared provider cooldown.
- Daily quota exhaustion is classified separately, fails promptly without repeated
  retries and is cached for the process. App errors carry a safe provider error
  code and Retry-After where applicable. UI messages retain the provider reason.
- Missing/invalid citations allow one bounded regeneration with explicit citation
  instructions; still-invalid drafts fail visibly.
- A separate evidence audit checks substantive drafts against their cited passages.
  Unsupported drafts are withheld as insufficient information; malformed audit
  responses fail visibly. The prompt explicitly disallows inferring that a policy
  does not exist merely because its details are missing.
- DOCX body paragraphs now remain with their section heading before chunking;
  tables keep their location metadata. Pipeline version changed to require new
  indexing. Existing documents must be re-added/reindexed to use this extraction.
- QA UI timeout increased to 240 seconds for paced generation, retry and audit.
  Document-list/delete timeouts remain 60 seconds.
- Admission budgets reserve the worst case of three provider calls (generation,
  citation retry, audit), each with the configured transport retry allowance.
  Production workspace/global quotas were not increased.

The final DOCX index contains 12 chunks rather than 61 paragraph-sized chunks;
the 12 by 384 embedding matrix is finite and normalized. Expected support sections
were selected for all 55 answerable questions. Section coverage remains a coarse
metric: the earlier run retrieved a heading without the actual rule for Q035.
The new selected passages include both the P1 target and emergency approval rule.

## Groq blocker and earlier partial run

A direct synthetic diagnostic confirmed HTTP 429, a 100-request daily limit,
zero remaining requests, and a provider reset of 24h0m0s. Safe diagnostic fields
are in `groq_quota.json`; no credentials are stored.

The earlier two-provider attempt under `../20261215T110643Z/` was interrupted once
the hard daily quota was confirmed. It used the older paragraph chunking and is
not merged into final-code results. It includes a Groq timeout and subsequent
daily-limit failures. Pacing cannot replenish a provider's hard account allowance.

Audited answers usually need two provider requests, so all 60 Groq cases need
roughly 115–120 calls before retries. The 100/day account requires either a higher
allowance or separate runs across reset periods. After quota is available, these
commands can split the full set while retaining separate results:

```powershell
. .\scripts\Activate-Project.ps1
# First reset period; allow headroom for retries and other account usage.
python -B scripts/evaluate_stress_corpus.py --live --providers groq --start-case 1 --end-case 30
# Subsequent reset period:
python -B scripts/evaluate_stress_corpus.py --live --providers groq --start-case 31 --end-case 60
```

No automatic future run has been scheduled. Do not begin larger-document testing
until Groq coverage and the Q022 false refusal are reviewed.

## Validation and evidence

- Mandatory offline core gate passed: 120 unit tests, all six retrieval fixtures,
  environment/lock checks and pip dependency checks.
- New regression coverage includes bounded citation repair, rejecting unsupported
  drafts, malformed audit output, provider pacing, Retry-After, daily-quota fast
  failure, UI quota messages and DOCX section boundaries.
- `report.json`: all 60 live Gemini responses, candidates, selected passages,
  configuration, embedding checks and mounted Gradio callback output.
- `assessment.csv` / `assessment.json`: reviewed per-question results. All Groq
  rows explicitly say pending; they are not fabricated failed requests.

Tests ran in isolated storage on a separate mounted app; the user's existing app
was not restarted. Restart it and re-add the DOCX to load the fixes and new chunks.
