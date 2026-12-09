# AI Study Workspace

A course workspace for grounding answers in your own documents, turning a deadline into a study plan, and measuring what you can recall.

## V2 workspace

- **Knowledge base** — separate course workspaces for TXT, PDF, Word, PowerPoint, and images. Scanned PDF pages and images use Tesseract OCR. Indexed passages keep their document and page, slide, or section location, and originals are available to their owner.
- **Ask workspace** — compare V1 TF-IDF, dense retrieval, and hybrid retrieval with reranking. Responses keep their citations linked to the original passage. Follow-up questions can use recent context.
- **Learning agent** — a LangGraph workflow reads profile, progress, and course evidence, optionally prepares a practice question, then checks dates and time limits. Users can edit, approve, or reject proposed plans. Approving a replan replaces unfinished future tasks for that course. Completed work stays in the progress history.
- **Practice and memory** — grounded quizzes, mistake review, observed accuracy, spaced review dates, and persistent learning preferences.
- **Technical showcase** — run the same 23 human-labeled demo questions against three retrieval strategies, or import a custom dataset. Review case-level retrieval and answers, record human grades for correctness, groundedness, and citation accuracy, and see measured latency and configured token-cost estimates. Execution traces show recorded tool calls, results, validation and fallbacks.
- **Try the demo** — starts a no-registration workspace with four sample sources. Demo accounts and records are isolated, have usage limits, and expire after one day.

### Run locally

Use Python 3.12 and Node 22 or later. Install Tesseract and the language packs needed by your sources to enable OCR. English is the default language. For example, install `tesseract-ocr-chi-sim` to use `chi_sim` for simplified Chinese.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix web ci
./scripts/dev.sh
```

Open the web app on port 3001 and choose **Try the demo**. The API listens on port 7861. SQLite data and original files are stored in the ignored `.data/` directory unless `STUDY_DATA_DIR` is set.

By default, retrieval runs locally with TF-IDF and corpus-derived latent vectors. Responses show extracted passages and can decline unsupported queries. Set `OPENAI_API_KEY` on the API process to enable provider embeddings, structured LLM answers, and model-assisted tool selection. The provider adapter accepts an OpenAI-compatible endpoint via `STUDY_MODEL_BASE_URL`, with model overrides documented in [.env.example](.env.example). In provider mode, the model receives the relevant passages and query. Provider failures appear as fallback steps in execution traces.

### Evaluate and test

The built-in benchmark uses known relevant **document** labels and includes unanswerable questions. Citation label precision measures document-label agreement. Human grades capture support at the claim level. Custom datasets accept objects with `question`, `documents` (exact filenames, or an empty array for unanswerable questions), and optional `answer_terms`. Cost estimates appear when the model reports usage and a unit price has been configured. Provider-backed runs continue on the API service and can be revisited from the evaluation lab.

```sh
PYTHONPATH=backend .venv/bin/python -m pytest backend/tests -q
npm --prefix web run build
# With the web and API running:
npm --prefix web exec -- playwright install chromium
npm --prefix web run test:e2e
```

Set `STUDY_TEST_POSTGRES` to a disposable database with pgvector to enable the PostgreSQL integration test. It creates and removes a uniquely named test schema. The GitHub Actions workflow runs the SQLite and PostgreSQL API checks, builds the web app, and exercises the production build in Chromium.

### Deploy

1. Deploy the API as a **Docker web service**, using [backend/Dockerfile](backend/Dockerfile) and the repository root as the build context. Expose port 7861 and set the health check to `/api/health`. For an HTTPS-inspecting build proxy, pass the trusted CA bundle as the BuildKit secret `build_ca`.
2. Provision PostgreSQL with pgvector, then set `DATABASE_URL` on the API. The database role needs permission to create the application's tables. Enable the vector extension ahead of time if your database role cannot create extensions. Production deployments should use a dedicated database/schema.
3. To use Supabase Auth and Storage, set the project URL and anon/publishable key, create a **private** Storage bucket, and set its name and the service role key on the API. Set `STUDY_SECURE_COOKIES=1` for HTTPS and `STUDY_LOCAL_ACCOUNTS=0` when using Supabase Auth. Keep model keys, database connection strings, and the Supabase service role key on the API host.
4. Import `web/` as a Next.js project on Vercel. Set `STUDY_API_ORIGIN` to the API service origin at build time. This keeps browser requests and session cookies on the frontend origin. Allow enough backend request time for OCR and provider-backed benchmark runs.
5. Open the deployed app and verify demo isolation, upload, a source-backed answer, plan approval, and evaluation under the deployed credentials and service limits.

## V1 · NLP baseline

The original Streamlit prototype remains runnable from the repository root with `pip install -r requirements.txt` and `streamlit run app.py`.

## V1 live demo

Try the app here: https://ai-study-workspace-yimeng.streamlit.app

A lightweight AI/NLP product prototype that turns fragmented course notes into structured study context.

**Built as a sample project for Product & Technology internship applications.**

## 1. Problem

University students often study from fragmented materials: lecture slides, PDFs, notebooks, recordings, and personal notes. Before they can actually revise, they spend significant time reorganising information manually.

The product question is:

> How might we reduce the time students spend organising course material while keeping AI outputs editable, transparent, and useful for action?

## 2. Target User

Primary user:
- University / postgraduate students
- Multiple modules with mixed technical and business content
- Need fast review, prioritisation and follow-up questions

## 3. Core Workflow

1. Add or upload course notes
2. Extract key topics
3. Rank important sentences / key points
4. Generate actionable study tasks
5. Let the user edit the workspace
6. Ask questions and retrieve the most relevant source passages

## 4. AI / NLP Role

This MVP intentionally uses lightweight local NLP rather than a hosted LLM API.

Current AI/NLP components:
- **TF-IDF topic extraction**
- **Sentence relevance ranking**
- **Retrieval-based question answering**
- **Editable generated study tasks**

Why start this way:
- No API key required
- Easy to test locally
- Keeps the MVP small and explainable
- Separates the product workflow from the model layer

## 5. Prototype

The prototype is built with:
- Python
- Streamlit
- scikit-learn

Run locally:

```bash
pip install -r requirements.txt
streamlit run app.py
```

## 6. What I Would Test With Users

I would test with 3–5 students and observe:

- Which outputs are actually useful?
- Are extracted topics too broad or too narrow?
- Do users edit the generated tasks?
- What information do they distrust?
- When do they still go back to the original source?
- Which workflow feels faster than using a generic chatbot?

Success signals:
- Reduced manual organisation time
- Higher completion of generated study tasks
- Fewer repeated searches through source notes
- Positive usefulness ratings

## 7. Next Iteration

The next version would add:

- PDF / PPT ingestion
- LLM-generated summaries and concept explanations
- RAG for grounded answers
- Source citations
- Long-term course workspace / memory
- Deadline-aware study planning
- Evaluation for hallucination, relevance, latency and task success

## 8. Product Decisions

### Why not fully automate the study plan?
Users should remain in control. AI output is editable because a study plan depends on exam format, deadlines, confidence level, and personal priorities.

### Why retrieval before generation?
For education, source-grounded answers matter. Retrieval makes it possible to show the user where an answer came from before adding an LLM generation layer.

### Why build a small MVP first?
The goal is to validate whether structured context and task generation solve a real workflow problem before investing in a more complex AI stack.

## 9. Product Story

**Problem → User → Workflow → AI Role → Prototype → Feedback → Iteration**

This project demonstrates:
- Product discovery
- AI-native workflow thinking
- Rapid prototyping
- User-centred design
- AI evaluation thinking
- Iterative product development

## Screenshots

### 1. Add Notes
![Add Notes](screenshots/01-add-notes.png)

### 2. Study Workspace
![Study Workspace](screenshots/02-study-workspace.png)

### 3. Ask Workspace
![Ask Workspace](screenshots/03-ask-workspace.png)

---

Created by **Yimeng Li**  
M.Sc. Smart Industries & Digital Transformation, National University of Singapore
