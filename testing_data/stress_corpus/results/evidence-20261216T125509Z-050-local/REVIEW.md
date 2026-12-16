# Local retrieval comparison

The same ten questions were run locally on a fresh index of the 50-block DOCX. The baseline is the 10-block run at `evidence-20261216T124304Z-local`. Explicit page breaks define the blocks, but physical page counts have not been checked in a renderer.

The 50-block index produced 92 finite, normalized 384-dimensional vectors, compared with 12 in the baseline. The required answer phrases were present for every answerable question. The revenue-only question selected no passages. Phrase checks do not prove complete semantic correctness.

| Question | Local comparison |
| --- | --- |
| Q001 backup retention | SEC-01 retained the 35-day fact. A UNIT-002 distractor was selected. |
| Q022 emergency approval | SEC-02 retained the incident commander fact. |
| Q035 two sections | OPS-01 and SEC-02 contained both facts. Two UNIT-008 passages also appeared. |
| Q032 contractor requirements | HR-01 and HR-02 included checklist and training facts. UNIT-008 also appeared. |
| Boundary approvals | FIN-02 included both approval table rows. |
| Q050 policy version | FIN-01 included the earlier cap and travel-date rule. UNIT-006 also appeared. |
| Q057 error codes | OPS-02 included both code meanings. Two UNIT passages also appeared. |
| Q052 international cap | FIN-01 contained the domestic-cap exclusion. No international cap was stated. |
| Q054 revenue | No evidence was selected. No indexed chunk contained the word revenue. |
| Partial backup and revenue | SEC-01 supplied 35 days. The other selected sources did not state revenue. |

Five questions included new UNIT distractors. On Q035 and Q057 two of four available source slots were filled by UNIT passages, despite the core facts remaining present. Mean selected passage text increased from 2,075 to 2,179 characters per question. This small synthetic corpus does not establish general performance or answer correctness.

`comparison.csv` contains both sets of selected passages with original distances. `passages.csv` contains the 50-block candidates and selection labels. `chunks.json` records the extracted index. No model or API calls were made. Distractor selection warrants investigation before a live run, especially for questions whose evidence spans more sections.
