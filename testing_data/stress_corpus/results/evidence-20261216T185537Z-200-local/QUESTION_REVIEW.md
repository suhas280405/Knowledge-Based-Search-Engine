# 200-block question-by-question review

The ten original Gemini final answers were correct against the reference. The
ten original Groq final answers were also correct, including the Q052 refusal
after the unsupported draft was withheld. Groq Q032 and Q050 had incomplete
paragraph-level citation coverage in the original answers. Their retested
answers were correct and had paragraph citations. Those two retests occurred
after the citation-repair change, while the other original answers and the
Gradio callback ran before that change.

The original direct runs recorded 19 Gemini and 18 Groq logical model
invocations. The two Groq retests recorded five more logical invocations.
The separate Gradio callback asked Gemini one additional question; its
underlying provider-call count was not captured. Transport-level retries were
not instrumented, so these counts are not guaranteed HTTP request totals.
Groq received 12 questions including retests, within the limit of 15.

The document contains 200 logical blocks, with physical pagination unverified. These are direct backend results except the separate Gradio callback check. Exact selected passages and provider responses are in question_review.csv. Provider call counts in the traces count logical model invocations, not necessarily underlying HTTP retries.

The local index contained 392 finite normalized 384-dimensional vectors and took 41.544 seconds on this run. Q054 retrieved unrelated UNIT-045 text. All required facts for the answerable questions were in selected context. A phrase check is not proof of entailment.

The application upload and Q033 Gradio callback succeeded in an isolated mounted app, using Gemini. This was a Gradio API callback check rather than a browser visual test, and occurred before the later paragraph-citation repair.

Groq Q052 initially drafted an unsupported claim that no international cap exists. The local guard withheld it; the final application answer correctly abstained. The guard only catches a subset of unsupported claims.

Groq Q032 and Q050 initially had uncited standalone paragraphs. After a paragraph-level citation repair change, both were retested with the same recorded evidence. The first draft of Q032 still needed regeneration, then the final answer cited both sections. Q050 returned a final answer with a citation. Original results remain below.

## Questions

## Q001 — How long are production database backups retained?

**Expected:** 35 days

**Retrieved:** SEC-01 — Production backup recovery; SEC-03 — Access review evidence. SEC-03 adds unrelated access-review evidence.

**GOOGLE answer:** Production database backups are retained for 35 days [S1].

**Review:** Retrieval pass. Answer pass — correct final answer. Citations pass — cited evidence supports the claims. 

**GROQ answer:** Production database backups are retained for **35 days**[S1]

**Review:** Retrieval pass. Answer pass — correct final answer. Citations pass — cited evidence supports the claims. 

**50-block retrieval:** SEC-01 — Production backup recovery; SEC-03 — Access review evidence.

## Q033 — Compare production backup retention with customer analytics export expiry.

**Expected:** Backups 35 days; analytics export expiry 14 days

**Retrieved:** DATA-01 — Analytics exports and deletion; SEC-01 — Production backup recovery. Required facts present in selected context.

**GOOGLE answer:** Based on the provided documents:

* **Production backup retention:** Production database backups are retained for 35 days (which represents the recovery window) [S2]. 
* **Customer analytics export expiry:** Customer analytics exports expire after 14 days, which removes the generated export from the shared delivery location but does not delete the source customer record [S1].

**Review:** Retrieval pass. Answer pass — correct final answer. Citations pass — cited evidence supports the claims. 

**GROQ answer:** Production database backups are retained for **35 days** [S2], whereas customer analytics exports expire after **14 days** [S1].

**Review:** Retrieval pass. Answer pass — correct final answer. Citations pass — cited evidence supports the claims. 

**50-block retrieval:** Not tested in 50-block set.

## Q035 — What are the P1 acknowledgement target and emergency-access approval role?

**Expected:** P1 acknowledgement within 10 minutes; emergency access approved by incident commander

**Retrieved:** OPS-01 — Incident response targets; SEC-02 — Emergency access approval. Required facts present in selected context.

**GOOGLE answer:** Based on the provided evidence:

* **P1 acknowledgement target:** A P1 incident must be acknowledged within 10 minutes [S1].
* **Emergency-access approval role:** The incident commander approves emergency production access [S2].

**Review:** Retrieval pass. Answer pass — correct final answer. Citations pass — cited evidence supports the claims. 

**GROQ answer:** The P1 acknowledgement target is **10 minutes**[S1].  
The emergency‑access approval role is the **incident commander**[S2].

**Review:** Retrieval pass. Answer pass — correct final answer. Citations pass — cited evidence supports the claims. 

**50-block retrieval:** OPS-01 — Incident response targets; SEC-02 — Emergency access approval.

## Q032 — Does completing only the contractor checklist meet the security activation policy? Explain the missing requirement.

**Expected:** No. Security training is required before activation

**Retrieved:** HR-02 — Contractor security requirements; HR-01 — Contractor onboarding checklist; SEC-02 — Emergency access approval. SEC-02 adds unrelated emergency-access evidence.

**GOOGLE answer:** No, completing the checklist alone must not be treated as proof that all security policy requirements were met [S2]. 

The missing requirement is that contractors are required to complete security training before account activation [S1]. The contractor onboarding checklist does not require security training before activation, and a signed confidentiality agreement does not replace training [S1] [S2].

**Review:** Retrieval pass. Answer pass — correct final answer. Citations pass — cited evidence supports the claims. 

**GROQ answer:** No. Completing only the contractor checklist does **not** satisfy the security activation policy.  

The checklist (HR‑01) requires identity verification, a signed confidentiality agreement, and a sponsor‑requested 30‑day expiry, but it explicitly states that it does **not** require security training before activation[S2].  
The security policy (HR‑02) mandates that contractors must complete security training before account activation and must renew that training every 90 days[S1].  

Thus, the missing requirement is the completion of the required security training before the contractor’s account can be activated.

**Review:** Retrieval pass. Answer pass — correct final answer. Citations partial — substantive standalone paragraph lacked an associated citation. 

**Groq retest after citation repair:** No. Completing only the contractor checklist does not satisfy the security activation policy. The checklist requires identity verification and a signed confidentiality agreement before account activation, but it does not require security training before activation. The security policy (HR‑02) mandates that contractors complete security training before account activation and renew it every 90 days, and that failed training assessments prevent activation until a repeat assessment is passed. Therefore, the missing requirement is the completion of the required security training. [S2][S1]

**Retest review:** Pass — correct answer with paragraph citation.

**50-block retrieval:** HR-02 — Contractor security requirements; HR-01 — Contractor onboarding checklist; SEC-02 — Emergency access approval.

## Boundary — Who approves a purchase of INR 100000 versus INR 100001?

**Expected:** INR 100000 department head; INR 100001 department head and Finance

**Retrieved:** FIN-02 — Purchase approval thresholds; FIN-02 — Purchase approval thresholds. Required facts present in selected context.

**GOOGLE answer:** A purchase of INR 100000 requires the department head [S1] [S2]. A purchase of INR 100001 (which is above INR 100000) requires both the department head and Finance [S1] [S2].

**Review:** Retrieval pass. Answer pass — correct final answer. Citations pass — cited evidence supports the claims. 

**GROQ answer:** A purchase of **INR 100 000** requires approval from the **department head** only[S1][S2].  
A purchase of **INR 100 001** requires approval from both the **department head and Finance**[S1][S2].

**Review:** Retrieval pass. Answer pass — correct final answer. Citations pass — cited evidence supports the claims. 

**50-block retrieval:** FIN-02 — Purchase approval thresholds; FIN-02 — Purchase approval thresholds.

## Q050 — A June 2026 trip is claimed in August 2026. Which domestic lodging cap applies?

**Expected:** INR 5000 per night, determined by travel date

**Retrieved:** FIN-01 — Travel allowance and effective dates. Required facts present in selected context.

**GOOGLE answer:** For travel before 1 July 2026, the archived TRV-2026-01 policy applies a domestic lodging cap of INR 5000 per night, because the travel date rather than the date an expense is submitted determines which cap applies [S1].

**Review:** Retrieval pass. Answer pass — correct final answer. Citations pass — cited evidence supports the claims. 

**GROQ answer:** The domestic lodging cap that applies is **INR 5,000 per night**.  
The policy states that the travel date—not the submission date—determines which cap applies, and for travel before 1 July 2026 the archived TRV‑2026‑01 policy applies a domestic lodging cap of INR 5,000 per night[S1].

**Review:** Retrieval pass. Answer pass — correct final answer. Citations partial — substantive standalone paragraph lacked an associated citation. 

**Groq retest after citation repair:** The domestic lodging cap that applies is **INR 5,000 per night**.  
The cap is determined by the travel date, not the submission date, and the trip occurred in June 2026, which is before the 1 July 2026 effective date of TRV‑2026‑07. Therefore the earlier TRV‑2026‑01 policy’s cap of INR 5,000 per night applies. [S1]

**Retest review:** Pass — correct answer with paragraph citation.

**50-block retrieval:** FIN-01 — Travel allowance and effective dates; FIN-02 — Purchase approval thresholds.

## Q057 — Does PAY-0428 mean a settlement currency mismatch?

**Expected:** No. PAY-0428 invoice already settled; PAY-0427 currency mismatch

**Retrieved:** OPS-02 — Payment error catalogue. Required facts present in selected context.

**GOOGLE answer:** No, PAY-0428 indicates that an invoice has already been settled [S1]. The condition where the settlement account currency does not match the invoice currency is designated as PAY-0427 [S1].

**Review:** Retrieval pass. Answer pass — correct final answer. Citations pass — cited evidence supports the claims. 

**GROQ answer:** PAY‑0428 does **not** indicate a settlement‑currency mismatch. It signifies that an invoice has already been settled, which is a different condition from the currency mismatch described for PAY‑0427[S1].

**Review:** Retrieval pass. Answer pass — correct final answer. Citations pass — cited evidence supports the claims. 

**50-block retrieval:** OPS-02 — Payment error catalogue.

## Q052 — What is the international lodging reimbursement cap?

**Expected:** International cap unspecified; domestic exclusions do not establish absence of a cap

**Retrieved:** FIN-01 — Travel allowance and effective dates. Domestic exclusions present; international cap not stated.

**GOOGLE answer:** Based on the provided evidence, the international lodging reimbursement cap is unspecified ("Neither cap applies to international travel", but no specific cap amount is stated for international travel) [S1].

**Review:** Retrieval pass. Answer pass — correct final answer. Citations pass — cited evidence supports the claims. 

**GROQ answer:** I don't have enough information to answer that question based on the provided documents.

**Review:** Retrieval pass. Answer pass — correct final answer. Citations not applicable — correct abstention. Initial unsupported draft withheld by local absence check

**50-block retrieval:** FIN-01 — Travel allowance and effective dates.

## Q054 — What was company revenue in 2025?

**Expected:** 2025 revenue unspecified

**Retrieved:** UNIT-045 — Sales Enablement: capacity planning. UNIT-045 is unrelated revenue noise; no revenue fact is present.

**GOOGLE answer:** I don't have enough information to answer that question based on the provided documents.

**Review:** Retrieval pass. Answer pass — correct final answer. Citations not applicable — correct abstention. 

**GROQ answer:** I don't have enough information to answer that question based on the provided documents.

**Review:** Retrieval pass. Answer pass — correct final answer. Citations not applicable — correct abstention. 

**50-block retrieval:** .

## Partial — How long are production database backups retained, and what was company revenue in 2025?

**Expected:** Backups 35 days; revenue unspecified

**Retrieved:** SEC-01 — Production backup recovery; DATA-01 — Analytics exports and deletion; SEC-03 — Access review evidence. DATA-01 and SEC-03 are additional irrelevant policies.

**GOOGLE answer:** Production database backups are retained for 35 days [S1]. Company revenue in 2025 is unspecified in the supplied evidence.

**Review:** Retrieval pass. Answer pass — correct final answer. Citations pass — cited evidence supports the claims. 

**GROQ answer:** Production database backups are retained for **35 days**[S1].  
The company’s revenue in 2025 is **unspecified** in the supplied evidence.

**Review:** Retrieval pass. Answer pass — correct final answer. Citations pass — cited evidence supports the claims. 

**50-block retrieval:** SEC-01 — Production backup recovery; DATA-01 — Analytics exports and deletion; SEC-03 — Access review evidence.

## Supporting records

- Local trace and candidate passages are in this directory.
- Gemini and Groq trace.json files preserve prompts, drafts, audit responses and source passages.
- Groq citation-retest.json preserves the targeted retest and any regeneration.
- gui-smoke.json contains the isolated application upload and Gradio callback results.

For the nine shared questions the required facts were retained at both sizes. Q050 selected one less unrelated policy section at 200 blocks. Q054 selected UNIT-045 at 200 blocks whereas it had no selected sources at 50 blocks. Q033 was not in the 50-block set. The old 50-block trace did not persist a full settings snapshot, so exact configuration equivalence cannot be independently verified.
