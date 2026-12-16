# Retrieval comparison after score-gap filter

The 50-block run uses the same ten questions and a fresh index. It is compared
with evidence-20261216T125509Z-050-local. The matching 10-block rerun is
evidence-20261216T130522Z-010-local, compared with
evidence-20261216T124304Z-local.

The distractors shared a generic term such as approval, role, or mismatch with
the question. The former filter retained any candidate sharing at least one
term, even when its vector distance was much worse than a strong first hit.
The new filter rejects some such candidates when the best distance is at most
0.20, the candidate is more than 0.12 farther away, and it matches at most one
non-generic term. Exact matching identifiers and numbers are exempt. This rule
does not apply to PDF page context.

| Measure | 10-block before | 10-block after | 50-block before | 50-block after |
| --- | ---: | ---: | ---: | ---: |
| Questions with all required checked phrases | 10/10 | 10/10 | 10/10 | 10/10 |
| Questions with selected UNIT passages | 0 | 0 | 5 | 0 |
| Mean selected passage characters | 2,075 | 1,737 | 2,179 | 1,478 |
| Indexed normalized vectors | 12 | 12 | 92 | 92 |

Q035 still selects both incident and emergency-access facts. Q032 retains both
contractor sections. Boundary retains both table rows. Q054 still selects no
passages. Q052 still contains the international exclusion and no stated cap.
Q001, Q022, Q032, Q050 and Partial still select some passages that are not
needed for the reference answer. In particular, filtering has not eliminated
all irrelevant text.

The comparison checks required phrases and selection, not answer quality.
The score-gap constants are heuristic. A relevant weakly ranked paraphrase
could be filtered, especially if a question needs facts from multiple
sections. Identifier exemptions and the tested Q035 case reduce but do not
eliminate that risk. The 10 and 50 blocks have not been verified as physical
page counts. No API or model calls were made.

See before_after.csv for the before and after selected passage text and
original distances. passages.csv includes all retrieved candidates and
selection labels. trace.json contains the structured results.
