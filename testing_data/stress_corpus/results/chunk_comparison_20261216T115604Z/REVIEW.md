# Gemini chunk-size and reranking comparison

Five fixed questions were run once for each of six configurations against a freshly indexed fictional 10-block DOCX. This calls the backend retrieval/generation pipeline directly, not the mounted API or browser. All calls were Gemini. Results are manually compared to the reference answers and evidence; one run is not a statistical reliability estimate.

| Chunk size / overlap | Ranking | Correct answers | Mean passage characters sent | Notable result |
|---|---|---:|---:|---|
| 500 / 100 | Vector | 5/5 | 1,265 | Q022 answered correctly |
| 500 / 100 | Hybrid | 5/5 | 1,278 | Q022 answered correctly |
| 1,000 / 200 | Vector | 4/5 | 2,809 | Q022 false refusal despite evidence |
| 1,000 / 200 | Hybrid | 5/5 | 2,809 | Q022 answered correctly |
| 1,500 / 200 | Vector | 4/5 | 2,809 | Q052 included a contradictory, unsupported statement; auditor accepted it |
| 1,500 / 200 | Hybrid | 5/5 | 2,809 | Q052 correctly reported the missing cap |

Q052 is counted correct when it states that the international cap is not specified, even if it also gives supported context about domestic caps. The 1,500/vector answer is incorrect because it says international caps do not apply to international travel; the source says the two domestic caps do not apply. Its auditor returned supported=true. Q022's refusal was returned directly without an audit.

The hybrid experiment first retrieves up to eight vector candidates, applies the existing 0.4 distance threshold, then combines vector and unique non-stopword overlap rankings using reciprocal-rank fusion and selects up to four. It is an experimental heuristic, not a cross-encoder or production feature. To reuse the current pipeline, its prompt's distance values are synthetic rank-order scores; actual vector distances are retained in results.json ranked_candidates. These altered metadata values are a confounder. The hybrid test can retrieve from eight candidates, while baseline retrieves four, so it tests the full candidate-and-ranking strategy rather than reranking alone.

Section lengths in this document mean the 1,000- and 1,500-character configurations selected the same text in these cases. Differences in their answers cannot be attributed to chunk size; Gemini responses can vary. The 500-character version sometimes returns overlapping chunks from the same section, which consumes candidate slots and may harm broader multi-section questions. The smaller context and 5/5 result justify further evaluation, not a production switch or claim of improvement.

comparison.csv summarizes outputs and context size. gemini_calls.csv captures exact message contents and raw model responses. results.json also includes selected passages and hybrid candidate scores. The reference-answer and category data are from the existing manifest.
