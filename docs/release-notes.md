# StudyPilot V2 portfolio delivery

| Milestone | Implementation and evidence |
| --- | --- |
| A | Bilingual schedule constraint extraction, scoped memory controls, and persistent planning and approval. [Acceptance](milestone-a.md) |
| B | Chinese and mixed-language OCR, partial indexing and retry, multilingual lexical retrieval, frozen before-and-after retrieval and answer evaluation. [RAG case study](rag-case-study.md) |
| C | Suggestions from learning activity and changes, approval of deduplicated drafts, and background restart recovery. [Adaptive learning and recovery](adaptive-acceptance.md) |
| D | Live and historical evidence labels, case diagnostics, report comparison and a technical showcase. [Evaluation experience](evaluation-experience.md) |
| E | PostgreSQL quotas and permissions, standalone or co-located worker, rollout and rollback procedures, and deployment cost comparisons. [Deployment options](portfolio-deployment.md) |
| F | Recorded product screenshots, captioned walkthrough, bilingual README, architecture diagrams, and résumé copy. [Gallery](../README.md#screenshot-gallery) · [Video](media/studypilot-walkthrough.mp4) · [Résumé](resume.md) |

The local release passed 64 backend checks including PostgreSQL and Chinese OCR, and four browser checks against the production web build. The local provider examples, the two real process interruptions, the feedback-to-replan run, and the co-located container probe have separate evidence records.

The production npm dependency audit reported zero known findings. The local Python scan flagged the bootstrap pip version. The development, CI and container installation paths now require a patched pip, and the repeated local scan reported zero known findings across the 87 scanned packages with pip 26.3.1. Branch history, screenshots and representative video frames were checked for credentials before publication.

The freshly frozen bilingual validation set missed the 80% refusal goal. Independent human citation-support review and hosted provider qualification remain release gates. A public deployment needs account access, explicit spending approval where required, and a protected cloud verification on the selected plan.
