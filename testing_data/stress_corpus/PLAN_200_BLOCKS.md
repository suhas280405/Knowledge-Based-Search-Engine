# 200-block RAG test plan

Use `northstar_200_blocks.docx` in a fresh workspace. This fictional document
has 200 explicitly separated logical blocks. Its physical page count has not
been verified in a renderer.

The ten questions below are a proposed evaluation set. Nine match the previous
50-block set. Q033 replaces Q022 so that the set explicitly requires evidence
from both the beginning and the end of the 200-block document. Q022 used
“break-glass,” which the document does not define, so its expected answer
depends on a synonym assumption. Preserve the other nine for comparison.

| ID | Question | Expected answer | Evidence in 200-block manifest |
| --- | --- | --- | --- |
| Q001 | How long are production database backups retained? | 35 days. | SEC-01, block 1 |
| Q033 | Compare production backup retention with customer analytics export expiry. | Production backups are retained 35 days. Customer analytics exports expire after 14 days. | SEC-01, block 1; DATA-01, block 200 |
| Q035 | What are the P1 acknowledgement target and emergency-access approval role? | Acknowledge within 10 minutes; the incident commander approves emergency production access. | OPS-01, block 156; SEC-02, block 23 |
| Q032 | Does completing only the contractor checklist meet the security activation policy? Explain the missing requirement. | No. Security training must also be completed before account activation. | HR-01, block 112; HR-02, block 134 |
| Boundary | Who approves a purchase of INR 100000 versus INR 100001? | INR 100000 requires the department head. INR 100001 requires both the department head and Finance. | FIN-02, block 89, approval table |
| Q050 | A June 2026 trip is claimed in August 2026. Which domestic lodging cap applies? | INR 5000 per night. The travel date determines the cap. | FIN-01, block 67 |
| Q057 | Does PAY-0428 mean a settlement currency mismatch? | No. PAY-0428 means an invoice was already settled; PAY-0427 means a currency mismatch. | OPS-02, block 178 |
| Q052 | What is the international lodging reimbursement cap? | The document does not specify it. The two domestic caps do not apply internationally; this does not establish that no international cap exists. | FIN-01, block 67; absence judgment |
| Q054 | What was company revenue in 2025? | The document does not specify it. | Absence judgment |
| Partial | How long are production database backups retained, and what was company revenue in 2025? | Backups are retained 35 days; 2025 revenue is not specified. | SEC-01, block 1; absence judgment |

The 200-block DOCX paragraphs and table cells contain no occurrence of
“revenue” and only one occurrence of “international,” in the domestic travel
policy. These are absence checks, not proof that the company had no revenue
or no international cap.

## Main deliverable

Produce a question-by-question review as the primary report. Include one row
per question and provider, preserving the full question and exact final
application answer. For a local refusal, record the exact response and note
that no provider was called. Retain the selected excerpts and section IDs,
including any irrelevant text sent to the model.

| Question | Expected answer | Actual answer | Retrieved evidence | Review |
| --- | --- | --- | --- | --- |
| Full question | Every required fact | Exact final answer, or untested with reason | Selected excerpts and section IDs | Retrieval, answer and citations graded separately with reasons |

For each dimension, use pass, partial, fail or untested, with a reason.
Preserve initial failures and later retest outcomes as separate records.
Store candidate distances, timing, chunk counts, model calls, raw drafts,
audit responses, configuration and complete prompts in supporting files.
Identify which evidence was actually sent to each provider.

## Review rules

* **Retrieval** passes for an answerable question only when selected context
  contains every required fact. Q033 needs both retention periods. Partial
  needs the backup fact and the context must not misstate revenue. Flag
  unrelated passages as retrieval noise even if all facts are present.
* For an unanswerable question, assess whether the selected context correctly
  supports saying the answer is unspecified. Q052 should preserve the
  distinction between the two domestic caps and any unstated international
  rule. For Q054, selecting unrelated text is noise, not automatically a
  failed answer. An empty result is not required for answer correctness.
* **Answer** passes when all supported parts are correct and missing parts
  are explicitly identified without invented facts. A blanket refusal for
  Partial is incomplete. Evaluate provider answers against this document's
  reference facts, not against the 50-block provider results.
* **Citations** pass when each factual claim is supported by its associated
  cited passage. A valid source label alone is insufficient. Mark citations
  not applicable for a fully unsupported question that correctly abstains.
* Quota, network and provider failures leave the affected answer and citation
  checks untested. Do not count them as either a pass or an incorrect answer.
  Treat an AI audit as supporting diagnostic information, not a final grade.

## Procedure

1. Check that the fresh workspace is empty. Upload only the 200-block DOCX,
   not the manifest or answer key. Record ingestion time, extracted text,
   chunk count, finite normalized vectors, and any configured size-limit errors.
2. Run all ten questions locally. Save candidate and selected passages, source
   locations, original vector distances, context sizes and retrieval timings.
   Review the whole selected text for each question, including both facts for
   Q033 and Q035, table rows for Boundary, and the distinction between an
   unstated international cap and a nonexistent cap.
3. Update or extend `scripts/check_evidence.py` before running the benchmark.
   Replace Q022 with Q033 for this set, requiring both the 35-day and 14-day
   facts. Change the Q054 check so unrelated selected text is recorded as
   noise and does not by itself block answer evaluation. Keep separate
   extraction, retrieval, answer and citation results. Record actual model,
   embedding, chunking, ranking, thresholds and context settings. Use matching
   settings for size comparisons or disclose differences.
4. Compare retrieval for the nine shared questions with the 50-block local
   run. Report missing facts, unrelated passages and changes in selected
   evidence. The reviewed 50-block run contains no Gemini or Groq answers,
   so do not present it as a provider-answer comparison. Evaluate Q033 as a
   new question for the 200-block test.
5. Once the local context has been inspected, run the ten through Gemini and
   assess the returned answer, citation-to-passage support, refusal or partial
   response, and provider errors against this reference. A model-generated audit
   is not proof of correctness.
6. Keep Groq within the authorized limit of 15 questions. Prioritize Q052,
   Partial, Q033, Boundary and Q032, then expand to the rest if quota permits.
   One question can use multiple calls for generation, auditing or retries.
   Stop on provider quota errors and record failures rather than silently
   retrying until they pass.

Record actual provider calls and failures, not just question counts. Note
whether each test was a direct backend run or a browser/API run. Include a
separate end-to-end upload and question check through the application before
claiming that the user-facing flow works. Do not upload this answer key as
evidence.

## Completion criteria

* All ten questions have a reviewed retrieval result and Gemini answer.
  For Groq, record a reviewed result for each question attempted and mark
  all remaining questions untested with a reason.
* All required facts for answerable questions are present in selected context.
* Reviewed answers contain no invented facts or unsupported citations.
  Missing-information and partial-answer cases behave as specified above.
* A fresh upload and representative questions work through the application.
* Fix observed defects, rerun affected questions and perform a small local
  regression check. Preserve original failures and respect the Groq limit.

If quota or connectivity prevents required provider checks, the checkpoint is
incomplete and the untested cases remain visible. A successful checkpoint is
evidence for this synthetic DOCX benchmark and can inform frontend work. It
does not establish performance on general documents or a physically verified
200-page PDF. PDF rendering and handling require a separate test.
