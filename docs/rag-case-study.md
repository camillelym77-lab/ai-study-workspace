# Bilingual RAG case study

## Reproducible comparison

The [frozen dataset](../evaluation/bilingual-v1.json) contains six author-written development cases and eight fresh validation cases. It was committed before changes. The original [30 development and eight historical holdout cases](../evaluation/rag-v2.json) are a separate reference. The newer validation results were opened only after the candidate code was committed. Ground-truth passages are identified by document and location. Each source in this small corpus has a single passage.

Both runs used identical corpus, queries, K=5, three context passages, Qwen3 0.6B Q4 at temperature zero and Nomic Embed Text v1.5. The [baseline](../evaluation/bilingual-v1-before.json) and [candidate](../evaluation/bilingual-v1-after.json) include commit, dataset hash, run ID, per-item latency, raw answers and error categories. TF-IDF provides the original retrieval-only control. Dense uses the original Nomic vectors. Hybrid variants add Han character bigrams and bounded translated lexical queries alongside Nomic. The candidate uses question-aware evidence review and diversified context on comparison questions.

| Validation strategy | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Reference terms matched | False refusals | Correct refusals | Mean citation label agreement | Mean latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| TF-IDF candidate | 0.30 | 0.08 | 0.40 | 0.323 | 1/5 | 3/5 | 2/3 | 0.667 | 1 ms |
| Dense candidate | 1.00 | 0.24 | 0.80 | 0.828 | 2/5 | 2/5 | 1/3 | 0.50 | 1,030 ms |
| Hybrid candidate | 1.00 | 0.24 | 0.90 | 0.902 | 3/5 | 2/5 | 2/3 | 0.625 | 1,185 ms |
| Hybrid + reranking baseline | 1.00 | 0.24 | 0.80 | 0.828 | 2/5 | 3/5 | 1/3 | 0.50 | 784 ms |
| Hybrid + reranking candidate | 1.00 | 0.24 | 1.00 | 0.975 | 3/5 | 2/5 | 2/3 | 0.75 | 1,226 ms |

Reranking ranks the labeled evidence earlier in this validation corpus, with about 442 ms more mean latency than its baseline. Its candidate still falsely accepts one out-of-scope question and refuses two answerable cases. Dense regressed on correct refusal in this sample. The 80% correct-refusal goal was missed by all four runs on the new validation split. Term matches are an automatic proxy for answer correctness. Passage-label agreement does not establish whether each citation supports each assertion. Faithfulness and the 90% human citation support threshold remain ungraded pending independent review. Real token counts are recorded in the reports. The models ran locally, and no dollar or energy cost was measured.

The largest errors occur after passage retrieval. Nomic found the labeled passages within five on this six-document corpus, while the model still missed cross-language or multi-source answers. Keep dimensions and weights fixed for comparison. A future multilingual embedding experiment would need a separate version, re-embedding every passage, and an untouched validation set. Never reuse Nomic indexes or scores for another model.

## Chinese OCR

The API and worker use Tesseract with `eng`, `chi_sim`, or `chi_sim+eng`. The Docker image and CI install the language packs. The real OCR regression creates Chinese and English source images and a scanned PDF with multiple pages. Good pages preserve their original page number when another page fails. Upload records include a readable warning and allow retry with another selected language. Retry keeps the old citation identifier for unchanged passages. The viewer identifies citations that changed on reindexing.
