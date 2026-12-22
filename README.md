# RAG Knowledge-Based Search Engine

## Overview

Development trackers: [Red core restoration](RED_CORE_RESTORATION_PLAN.md) and
[Orange recruiter-demo readiness](ORANGE_DEMO_READINESS_PLAN.md).
Current backend testing status and agent handoff:
[Backend progress tracker](D:/Knowledge-Based-Search-Engine/BACKEND_PROGRESS_TRACKER.md).
Retrieval-Augmented Generation (RAG) system for intelligent document Q&A. Upload documents, ask questions, and get AI-powered answers using Google Gemini. Each user has a private, secure knowledge base.

## Key Features
- **Universal Document Support:** PDF, DOCX, TXT, Markdown
- **Personal Knowledge Bases:** Isolated, user-specific document storage
- **AI-Powered Answers:** Google Gemini integration for intelligent responses
- **Semantic Search:** Vector-based retrieval for contextually relevant results
- **Modern UI:** Responsive web interface with enhanced chat experience
- **Query Expansion:** Advanced retrieval through question paraphrasing

## System Architecture
| Component         | Technology                | Purpose (One Line)                       |
|-------------------|--------------------------|------------------------------------------|
| Backend API       | FastAPI                  | High-performance REST API                |
| Frontend UI       | Gradio                   | Interactive web interface                |
| RAG Pipeline      | LangChain                | Document processing & Q&A                |
| AI Engine         | Google Gemini            | Advanced answer generation               |
| Embeddings        | HuggingFace Transformers | Semantic document encoding               |
| Vector Store      | ChromaDB                 | Efficient similarity search              |
| Document Pipeline | Custom                   | Multi-format text extraction             |

## Data Flow Architecture
                                 ┌─────────────────┐
                                 │  1. Upload PDF  │
                                 │  DOCX, TXT, MD  │
                                 └────────┬────────┘
                                          │
                                          ▼
                                 ┌─────────────────┐
                                 │  2. Extract &   │
                                 │  Chunk Text     │
                                 └────────┬────────┘
                                          │
                                          ▼
                                 ┌─────────────────┐
                                 │  3. Generate    │
                                 │  Embeddings     │
                                 └────────┬────────┘
                                          │
                                          ▼
                                 ┌─────────────────┐
                                 │  4. Store in    │
                                 │  Vector DB      │
                                 └────────┬────────┘
                                          │
                                          ▼
                                 ┌─────────────────┐
                                 │  5. Ask         │
                                 │  Question       │
                                 └────────┬────────┘
                                          │
                                          ▼
                                 ┌─────────────────┐
                                 │  6. Retrieve    │
                                 │  Relevant       │
                                 │  Chunks (RAG)   │
                                 └────────┬────────┘
                                          │
                                          ▼
                                 ┌─────────────────┐
                                 │  7. Generate    │
                                 │  Answer with    │
                                 │  Gemini AI      │
                                 └────────┬────────┘
                                          │
                                          ▼
                                 ┌─────────────────┐
                                 │  8. Return      │
                                 │  Response       │
                                 └─────────────────┘

---
## Screenshots
**User Interface:**
![User Interface](screenshots/image1.png)
![User Interface](screenshots/image2.png)
![User Interface](screenshots/image3.png)
<!-- 
**API Endpoints:**
![API Endpoints](static/screenshot_api.png) -->

## Installation & Setup

### Troubleshooting document answers

Use **My documents** for uploaded files, or the combined mode for uploads plus
samples. Built-in mode only searches the shared collection. Refresh starts a new
empty workspace; verify the filename still appears as **Ready to search**.
Seeing a filename in **Choose documents** only means the file is staged. Click
**Add documents** to extract/index it. The personal-question preflight checks the
current indexed catalog and shows **Add documents first** without calling an AI
provider when that workspace has no ready passages.

The API's `retrieval` diagnostics distinguish `no_candidates` (empty/no visible
index), `filtered_out` (candidates rejected), `provider_abstained` (passages reached
generation but did not support an answer), and `retrieved`. Counts contain no
document passages or tokens. The UI explains these cases beneath the answer.

PDF queries containing a person's name can match the opening chunk more strongly
than a later certification or job section. With `RAG_PDF_PAGE_CONTEXT=true`, a
strong PDF hit also permits other retrieved candidates from that same document,
owner, collection and page, within the existing top-k/context bounds. This does
not change the global distance cutoff, fetch the entire file, or guarantee a
complete answer for every multi-page document. Missing facts must still abstain.
Existing indexes work without re-embedding. Restart the app after code changes.

For an offline inspection without uploading to an AI provider, run:

```powershell
python -B scripts/inspect_retrieval.py "path\to\document.pdf" --query "What are the certifications?"
```

This checks extraction, finite nonzero embeddings/normalization, raw distances,
and selection with/without PDF page context in disposable storage. It prints
locations/counts, not document passages, and never changes the original index.

### Orange deployment candidate

`python -B deploy.py` serves the maintained Gradio interface and FastAPI together
on port 7860 (`PORT` overrides it). Activate the project environment first. The
existing local development launcher remains available below.

The candidate [Dockerfile](Dockerfile) uses Python 3.12.16, the existing Poetry
lockfile, Cloudflare Workers AI embeddings, and an unprivileged user. The production
image does not prepare local embedding model files. Set `CLOUDFLARE_ACCOUNTID` and
`CLOUDFLARE_APITOKEN` as runtime secrets; never pass them as build arguments.
Local Python use defaults to `EMBEDDING_PROVIDER=local`. The separate verification
image prepares the local embedding model for its existing offline checks.
Use a fresh storage root when changing embedding providers: vectors made by
different models are incompatible. The container uses a new Cloudflare-specific
storage path; visitor data in any older path is not automatically migrated.
The Cloudflare model defaults to a 0.85 squared-L2 retrieval cutoff; local
`thenlper/gte-small` retains its 0.4 default. `RAG_MAX_DISTANCE` overrides either.
On a 60-question fictional document benchmark, 0.85 selected every labeled support
section for 55 answerable questions; two of five unanswerable questions also
selected topical evidence. Section coverage does not prove answer correctness.
The cutoff is provisional and should be evaluated on representative documents.
Run `EMBEDDING_PROVIDER=cloudflare python scripts/evaluate_cloudflare_retrieval.py`
to repeat the retrieval comparison; `--live-sample` additionally sends five
fictional questions and selected evidence to the configured Google model.
Local `.env`, caches and visitor data are excluded from the build context.
The production image has built and run on Render's Linux free instance. The
deployed static frontend is at https://knowledge-search-frontend.vercel.app/.
A synthetic browser test covered upload, a cited Google answer, source display,
conversation restoration and deletion. A separate restart test verified that a
temporary workspace and its document survived replacement of the Render instance.
This is a small demo check, not a sustained-load or availability guarantee.

On a Linux Docker host, run the offline acceptance build before the production
build. The verification target runs the core tests, retrieval fixtures and mounted
HTTP/UI smoke without provider keys or paid generation:

```sh
docker build --target verification -t rag-demo-check .
docker build --target production -t rag-demo .
docker image inspect rag-demo --format '{{.Size}}'
docker run --name orange-demo --init --cpus=2 --memory=16g -p 127.0.0.1:7860:7860 -e LLM_PROVIDER=mock rag-demo
```

From another terminal, check `http://127.0.0.1:7860/health`, `/ready`, the UI,
and `docker stats --no-stream orange-demo`. Record image size, build/start time
and memory before accepting the host. This command uses visibly labeled mock
answers. Live mode needs runtime Gemini/Groq secrets and separate acceptance;
never pass keys as image build arguments. Public HTTPS hosting is tracked in O6.

The production image uses `STORAGE_PROVIDER=supabase`: anonymous sessions, document
catalogs, quotas and Cloudflare vectors reside in the private `knowledge_demo`
Postgres schema. Apply `scripts/supabase_schema.sql` once to the intended Supabase
project and configure `SUPABASE_DATABASE_URL` as a Render secret using the session
pooler. Uploaded files are staged locally and removed after extraction; extracted
passages and vectors are stored in Postgres. Workspaces expire and are cleaned up;
browser conversation history remains tab-local. No backup guarantee is provided.
The backend uses one worker and a pool of at most four database connections.
The default 400 MiB database guard leaves headroom below the free database quota;
it is a conservative application guard, not a guarantee of total platform usage.
The hosted service uses a single instance with bounded concurrency; it does not
load-balance requests across multiple backend instances. A two-request test
produced one cited answer and one busy response. Render sampled roughly 150 MiB
at peak during the small hosted test, below its 512 MiB memory limit; brief peaks
between samples and larger workloads were not measured.
See the [Orange plan](ORANGE_DEMO_READINESS_PLAN.md)
for the proposed host/budget, measurements and remaining gates.

### Anonymous workspace limits (Orange O2)

New workspaces expire after 24 hours. The API cleans registered expired document
stores and ingestion temp files at startup and every five minutes, deferring active
requests and retrying file errors. Unknown historical stores and the default index
are preserved. Gradio staging is cleaned separately; deletion is not guaranteed
during downtime or file-lock failures. Refresh creates a new workspace. The
**Start new workspace** button clears the old view and creates an empty workspace;
it does not restore previous documents. Use non-sensitive demo files.

Defaults: 10 documents / 2,000 chunks per workspace, 64 MiB workspace and 512 MiB
global disk admission watermarks, one concurrent ingestion and two generations.
Disk admission includes Gradio staging, but is not an exact filesystem quota.
The bounded GUI queue holds 16 events. Generation bodies are limited to 64 KiB.

Live requests reserve a daily provider-attempt allowance (40 per session, 400
globally), including configured retries and optional expansion. Comparison reserves
both requests. Unused reservations are not refunded; these are not token counts or
billing caps. Counters survive API restart and reset at 00:00 UTC. Session creation
is also bounded globally (100/day). Loopback GUI traffic shares the 30/minute host
limit; forwarded IP headers are not trusted. Run exactly one API worker.

Settings are documented in [.env-template](.env-template). Provider-account billing
limits remain an explicit pre-deployment check in Orange O6.1a. The [Orange plan](ORANGE_DEMO_READINESS_PLAN.md)
records cleanup boundaries, verification and limitations.

### Maintained frontend (Orange O3)

The Gradio workspace puts **add documents -> ask -> check sources** on one page.
Choose Gemini, Groq or Compare both; choose your documents, the built-in collection,
or both. The mounted entry point prepares the shipped fictional sample collection
before serving traffic; standalone local launchers use the preparation command below.
Select a citation to focus its source, then expand the passage. Comparison keeps a
successful answer visible if the other provider fails and stacks on mobile screens.

Manage documents through the filename picker; clear-all requires confirmation.
The UI shows upload limits, busy/expiry guidance and processing feedback, with
light/dark styles, keyboard focus and safe rendering of answers and document text.

Local UI acceptance previews use **synthetic documents and labeled mock answers**:
[desktop](screenshots/o3-desktop.png), [mobile](screenshots/o3-mobile.png),
[dark mobile](screenshots/o3-dark-mobile.png). These are not hosted/live-provider
screenshots. Deployment remains paused; quality/browser/load acceptance continues
under O5 before public release.

### Try without uploading (Orange O4)

Select **Sample question → Try a sample → Ask question**. The selector offers a
supported fact, a two-document answer, a missing-salary question that should
abstain, and a Gemini/Groq comparison. It selects **Built-in documents** and
does not upload anything or search your personal documents. Selecting a sample
does not call an answer provider; Ask does. Comparison sends two independent
requests. Use **My documents** to return to searching your uploads.

The [versioned synthetic corpus](examples/demo/README.md) contains two fictional
Markdown documents dedicated under CC0 1.0, separate from visitor workspaces.
`python -B deploy.py` seeds it before accepting traffic, with cached local CPU
embeddings and no generation calls. The candidate image includes the corpus.
For the existing two-process local launcher, stop the server, activate the project
environment, then run:

```powershell
python -B scripts/prepare_demo_samples.py
python -B start_enhanced_app.py
```

Preparation is idempotent for unchanged content/settings, preserves unrelated
default documents, and never clears visitor data. Use fresh default storage for
the public demo so only the shipped samples are in its built-in collection.
Embedding/chunk-setting changes require an intentional offline rebuild and renewed
evaluation. An unprepared local collection makes Try a sample show an unavailable
message; uploads and the fallback remain usable.

**Preview if AI is unavailable** contains a source-backed illustrative answer and
a clearly labeled earlier local screenshot with synthetic mock answers. It makes
no live-provider claim. The README screenshots remain available while the host is
asleep or starting. Real sample-answer quality and hosted acceptance remain O5/O6.

The maintained Windows runtime is Python **3.12.16** (64-bit). Python 3.12
receives security support through October 2028. Older notebooks and CV-specific
GUI variants are outside this maintained startup path.

### Environment and dependencies

From the project root in PowerShell, with an existing Python available to bootstrap:

```powershell
.\scripts\Setup-Project.ps1
. .\scripts\Activate-Project.ps1
python -B scripts/verify_environment.py
```

Setup installs a pinned uv tool, Python 3.12.16, an isolated Poetry 2.2.1 tool,
and the packages from `poetry.lock`. Runtime, `.venv`, tools, caches and temporary
files are all inside this checkout. In this D: checkout they stay on D:. It does
not register Python globally. Activate the project in every new terminal.
An existing bootstrap interpreter may remain on C:; it only installs uv into the
explicit project-local target. Use `-BootstrapPython <path>` to select it.

If `.venv` uses an older Python, preserve it before running setup. The migration
in this checkout saved the previous environment as `.venv-r1-backup`; it is no
longer active. Setup refuses to silently reuse an incompatible environment.
Poetry runs in `.cache/poetry-tool`, separate from application dependencies.

To update dependencies intentionally, use the isolated tool and review the lock:

```powershell
. .\scripts\Activate-Project.ps1
& .\.cache\poetry-tool\Scripts\python.exe -m poetry lock
& .\.cache\poetry-tool\Scripts\python.exe -m poetry install
python -m pip check
```

Network access is needed for initial setup and model preparation. Do not use
`--user` or install application packages into the bootstrap interpreter.

### Configuration

Copy `.env-template` to `.env` only if `.env` does not already exist. Preserve an
existing API key when updating configuration. Settings read the checkout's `.env`
regardless of the current working directory; process environment variables take
precedence.

| Setting | Meaning |
| --- | --- |
| `STORAGE_ROOT` | Uploads, raw documents, and personal vector-store parent; default `data` |
| `DATA_DIR` | Default vector-store directory; legacy values remain supported |
| `VECTOR_COLLECTION` | Collection shared by indexing and retrieval; default `langchain` |
| `EMBEDDING_MODEL` | One shared model for indexing and querying |
| `EMBEDDING_MODEL_DEVICE` | `cpu` by default; `mps`/`cuda[:N]` must exist locally |
| `EMBEDDING_NORMALIZE` | Shared embedding normalization, default `true` |
| `EMBEDDING_LOCAL_FILES_ONLY` | Default `true`; runtime does not implicitly download models |
| `LLM_PROVIDER` | `google` for real generation; explicit `mock` for offline development |
| `CHAT_MODEL` | Gemini model ID; template uses `gemini-3.5-flash-lite` |
| `GOOGLE_API_KEY` | Required for real generation; never committed or printed |
| `GROQ_API_KEY` | Required when choosing Groq answers or comparing both providers |
| `GROQ_CHAT_MODEL` | Groq answer model; defaults to `openai/gpt-oss-20b` |
| `LLM_TIMEOUT`, `LLM_MAX_RETRIES` | Bounded provider request settings |
| `RAG_QUERY_EXPANSION` | Optional extra query-generation call; default `false` |
| `RAG_EXPANSION_MAX_ALTERNATIVES`, `RAG_EXPANSION_TIMEOUT` | Up to three alternatives, and the provider's single-request timeout in seconds |
| `API_HOST`, `API_PORT` | Default `127.0.0.1:8082` |
| `API_BASE_URL` | Optional client-facing URL; otherwise derived from API host/port |
| `GUI_HOST`, `GUI_PORT`, `GUI_SHARE` | Default `127.0.0.1:7860`, public sharing disabled |
| `CORS_ORIGINS` | JSON array of permitted frontend origins |

All relative data paths resolve from the checkout root. Existing Chroma
collections are not migrated or merged automatically. If an older index uses
`documentation`, select that collection explicitly; use the same embedding model
and normalization that originally created the index, or reindex intentionally.
The default indexer no longer recursively deletes the existing vector directory.

The Ask Questions knowledge-base selector offers **default** (the shared index),
**personal** (the selected local user's index), and **combined** (both). The API
uses `/generate-answer` with no `user_id` for default, `user_id` for personal,
and `user_id` plus `use_combined=true` for combined. An empty personal index
does not fall back to default; an unavailable store returns an error. Combined
results use the shared embedding configuration, rank by distance, deduplicate
identical passages, and share the configured top-k and context limits. Citations
identify their `knowledge_base`.

Recruiters use the app without login. The GUI creates an anonymous session with
its own workspace. API clients first call `POST /sessions`, retain the returned
`token` and `user_id`, and send `Authorization: Bearer <token>` on document and
generation requests. Supplied IDs must match the session owner. End a session with
`DELETE /sessions/current`. Sessions expire after 24 hours by default.
The server stores token hashes; possession of the token grants workspace access.

The GUI keeps state per browser connection. Refresh starts a new workspace; there
is no recovery account. API tokens survive server restart until expiry. Legacy
workspaces cannot be claimed through the API. Expiry does not erase disk data;
automatic cleanup and deployment disk quotas remain follow-ups. Use HTTPS for a
remote demo. Request and session creation limits are per API process.

Query expansion is off by default. If enabled it makes one extra call through
`LLM_PROVIDER` (Gemini or explicit mock), independent of the answer provider.
The original query is always searched; validated distinct alternatives are
searched as well. If generation fails or yields no valid alternatives, only the
original is searched. The response's `expansion_status` and `questions` report
what happened. Provider timeout is bounded by `RAG_EXPANSION_TIMEOUT`, with no
expansion retries and a 256-token output cap; actual end-to-end latency also
includes retrieval and answer generation. `/generate-questions` is an optional,
separate configured-provider operation; it does not generate or index questions
during document ingestion.

Prepare the embedding model once, while network access is available:

```powershell
python scripts/prepare_models.py
```

This downloads into the project cache when the activation script has been used.
Model access depends on the configured provider/account. Review the current
[Gemini model catalog](https://ai.google.dev/gemini-api/docs/models) if generation
reports an unavailable model. The API never switches to mock output on failure.
The verified restoration default is `gemini-3.5-flash-lite`. The previous
`gemini-3.8-flash` setting appeared in the model catalog but timed out during
generation with this project's credential. A successful catalog/readiness check
does not establish that a model can generate; run the opt-in live checks below
after intentionally changing `CHAT_MODEL`.

### Start and diagnose

Final core verification (activate the project first):

```powershell
python -B scripts/verify_core.py
python -B scripts/verify_startup.py
```

The first command includes environment/lock versions, dependency consistency,
all regression tests (including anonymous isolation), and dataset retrieval checks.
The second starts real API/GUI processes with cached embeddings and explicit mock
generation. Both use synthetic fixtures and keep test data inside D:.

Opt-in live acceptance sends synthetic prompts and may incur provider charges:

```powershell
python -B scripts/evaluate_r7.py --live --provider google --report examples/r7_google_report.json
python -B scripts/evaluate_r7.py --live --provider groq --report examples/r7_groq_report.json
python -B scripts/verify_startup.py --live --groq
```

Dataset `examples/r7_dataset.json` version 1.0 covers six small synthetic cases.
Core fixture gates are 100% supporting-passage recall, expected-fact/abstention
matches and source-reference correctness, no successful fixture injection,
at most 90 seconds per answer and an estimated $0.02 per six-case provider run.
These are demo acceptance gates, not a production accuracy benchmark. Estimates
use returned tokens and standard uncached text rates verified on 2026-12-12:
[Gemini pricing](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite)
and [Groq model pricing](https://console.groq.com/docs/model/openai/gpt-oss-20b).
They exclude unreported failures/retries and are not your account bill.

To repeat a fresh locked installation and startup on the project drive:

```powershell
.\scripts\Verify-CleanInstall.ps1
# Add -Live to run live HTTP comparison as well.
```

This preserves `.venv`, retains the verification environment under `tmp`, and
uses the runtime/tooling installed by R1. Initial runtime/tool bootstrap itself
remains `scripts/Setup-Project.ps1`.

Backend only:

```powershell
python main.py
```

Maintained GUI, in another activated shell:

```powershell
python src/ragchallenge/gui/enhanced_main.py
```

Or start both with automatic child-process cleanup:

```powershell
python start_enhanced_app.py
```

The combined launcher waits for HTTP liveness rather than sleeping for a fixed
five seconds. It stops the other child if either service fails. API docs are at
`http://127.0.0.1:8082/docs`; the default GUI is `http://127.0.0.1:7860`.
Change the settings above to use other ports.

- `GET /health`: HTTP 200 means the process is alive. It does not initialize RAG.
- `GET /ready`: HTTP 200 means configured local provider initialization, embedding
  initialization, and vector-store access succeeded. Missing configuration,
  uncached models, or unusable storage yields HTTP 503 with safe diagnostics.
- Readiness does not make a Gemini API request. It reports
  `provider_request_verified=false`; initialized credentials may still be invalid,
  lack model access, or hit quota/network errors when generation is attempted.
- Readiness in explicit mock mode labels the mode. It is not a live-model check.

For an offline startup check in a temporary shell:

```powershell
$env:LLM_PROVIDER = "mock"
python main.py
```

Mock mode still requires the actual embedding model for retrieval readiness;
`/health` remains available without it. Close that shell to discard the override.

### Verify restored core

```powershell
python -B scripts/verify_environment.py
python -B -m unittest discover -s tests -p test_*.py -v
python -B scripts/verify_startup.py
python -m pip check
```

The automated suite uses deterministic fixture embeddings and mocked provider
calls, alongside real Chroma persistence. It does not spend Gemini credits or
measure answer quality. See [the restoration tracker](RED_CORE_RESTORATION_PLAN.md)
for live smoke results, limitations, and the next tasks.

The subprocess smoke check uses the real cached embedding model, temporary Chroma
storage, and an explicitly mocked LLM. It starts the API and GUI on temporary
ports, exercises their HTTP endpoints, and stops its own child processes. On
Windows, the shell must permit termination of those child-process trees.

## Document lifecycle (R3)

Uploads now return a `document_id`. Use that ID for replacement and deletion;
filenames are display labels, so different files with the same name remain
independent. Reuploading already indexed identical bytes with the same file type in the same
owner scope returns the existing ID with `duplicate=true` and creates no new
chunks. A changed filename alone does not create another copy.

Document records are persisted in a per-collection SQLite catalog alongside
Chroma. Records contain owner, filename, SHA-256 content hash, file type, status,
generation, and chunk IDs. Keep the catalog and vector files together when
backing up or restoring an index. Do not manually remove catalog files.

- Normal states are `processing`, `ready`, `failed`, and `deleting`.
- Replacement publishes a new generation only after every chunk is indexed.
  Failed replacement retains the previous ready generation and records
  `last_error`. Files accepted for processing that fail extraction/indexing appear
  as failed records and can be retried. Pre-validation rejections create no record.
- Incomplete and retired generations are excluded from application similarity
  retrieval. Pending indexing/deletion cleanup is recovered on the next
  document-management operation; a storage failure returns 503 rather than an
  empty list or false success. A successful replacement may report
  `cleanup_pending=true` while old physical chunks await cleanup.
- Mutating operations are serialized per collection with a cross-process SQLite
  lock. This is a recoverable publication protocol across SQLite and Chroma,
  not a single transaction spanning both stores. Long-running background jobs
  and larger-scale ingestion belong to Orange.
- PDF chunks preserve one-based page numbers. DOCX extraction preserves heading,
  paragraph/table locations and basic table text. Markdown chunks retain section
  titles. UTF-8, BOM-marked UTF-16, and Latin-1 fallback text are supported.
- Blank/scanned PDFs without extractable text, encrypted PDFs, corrupt files,
  binary text, and unsupported types return explicit errors. OCR and advanced
  layout extraction remain later work.
- Uploaded originals are temporary and removed after processing; extracted
  passages and source-location metadata remain in Chroma. Retrying a failed
  upload requires the original file again. This stage does not provide original
  file downloads. Developer-provided raw seed files remain in `data/raw`.
- Historical chunks are adopted into legacy document records without
  re-embedding. Their original file hashes are unknown until replacement.
  Previously merged same-filename legacy uploads cannot be separated without
  the original files. Newly uploaded files have independent identities.

Configurable defaults: 10 MiB per file, 10 files per batch, 1,000,000 extracted
characters, 1,000 PDF pages, 2,000 chunks, and 50 MiB declared DOCX uncompressed
content. See `.env-template` for `MAX_*` and `DOCUMENT_*` settings. Request bytes
are also bounded before multipart parsing, allowing 64 KiB of envelope overhead
per file. File copying uses 64 KiB reads; parsing/indexing runs outside the API
event loop. Reverse-proxy limits and broader per-user quotas are later controls.

Listing and deletion do not require downloading/loading an embedding model.
Clear-all requires `confirm=true` and removes documents through the catalog,
without recursively deleting an open Chroma directory. The maintained GUI shows
document IDs/statuses and requires a confirmation checkbox before clear-all.

Owner scope currently comes from `user_id`. **It is not authentication.** R6
will resolve the owner from an authenticated identity and enforce authorization;
do not expose the current API as a private multi-user service yet.

Run the lifecycle regression checks after activation:

```powershell
python -B -m unittest discover -s tests -p test_r3_documents.py -v
```

`scripts/verify_startup.py` now also verifies upload deduplication, replacement,
real API-process restart persistence, retrieval, and ID-based deletion, using
actual cached embeddings and explicit mock generation.

## API Usage

In the maintained GUI, choose **Gemini**, **Groq**, or **Compare both** under
Answer provider. Compare both sends the same question to each provider using
the selected document collection and retrieval settings, then displays their
answers side by side with source details. Either provider's error is displayed
in its own panel. The Groq model is an answer-generating chat model.

API callers can pass `provider=google` or `provider=groq` to `/generate-answer`
or `/generate-answer-personal`. Omitting it preserves the configured default.
Responses identify `provider` and `model`, and use the same source/citation contract.
Explicit selection uses that real provider even if the development default is mock.
Set `GROQ_API_KEY` in `.env` and restart the API to enable Groq. No additional
dependency installation is needed.

Live Groq verification:

```powershell
python -B scripts/verify_startup.py --live --groq
```

Answer responses include `sources` with citation labels, filename, document and
chunk IDs, source location, passage, and Chroma distance. `citations` identifies
the labels used by the generated answer. Invalid or missing labels cause a 503;
matching labels alone do not prove that every claim is supported. Empty or
distance-filtered retrieval returns an insufficient-information answer.
`RAG_TOP_K` and `RAG_CONTEXT_CHARS` are configurable. `RAG_MAX_DISTANCE`
defaults to **0.4 squared L2** for normalized local `thenlper/gte-small`
embeddings. Eight synthetic queries separate answerable facts (0.065–0.141)
from unrelated topics (0.546–0.630). This is a small restoration baseline;
recalibrate for your corpus, embedding model, normalization, or distance metric.
The Cloudflare embedding provider instead defaults to **0.85 squared L2**.
Relevance does not guarantee that a passage answers a question; the generation
prompt separately requires abstention for missing facts.

```powershell
python -B scripts/evaluate_r4.py
# Opt-in: six synthetic Gemini checks; save answers, sources and citations on D:
python -B scripts/evaluate_r4.py --live --report tmp/r4-live-evaluation.json
# Opt-in: real HTTP upload -> cited answer, plus restart and GUI smoke
python -B scripts/verify_startup.py --live
```

Live checks use the checkout credential without printing it. Offline checks use
explicit mock generation and real cached embeddings. See the restoration plan
for actual results. The live fixture checks cover a cited fact, missing-fact
abstention, multiple-source citations, and instruction/role/citation injection
attempts. The HTTP smoke also verifies a retrieved injected document, source
locations, and abstention through the actual application. Passing these fixtures
does not establish resistance to every prompt injection or support for every
claim on arbitrary documents; broader evaluation remains part of R7.

**Upload Document:**
```bash
curl -X POST "http://localhost:8082/documents/upload?user_id=my-user-123" -F "file=@/path/to/document.pdf"
```

**List Documents:**
```bash
curl -X GET "http://localhost:8082/documents/list/my-user-123"
```

**Ask Question:**
```bash
curl -X POST "http://localhost:8082/generate-answer?user_id=my-user-123" \
  -H "Content-Type: application/json" \
  -d '{"messages": [{"role": "user", "content": "What is the main topic?"}]}'
```

**Replace Document (keep its ID):**
```bash
curl -X PUT "http://localhost:8082/documents/my-user-123/DOCUMENT_ID" -F "file=@/path/to/replacement.pdf"
```

**Delete Document by ID:**
```bash
curl -X DELETE "http://localhost:8082/documents/my-user-123/DOCUMENT_ID"
```

**Clear Knowledge Base (explicit confirmation):**
```bash
curl -X POST "http://localhost:8082/documents/clear/my-user-123?confirm=true"
```

## Example Workflow
1. Upload document
2. Ask a question
3. Get AI-powered answer

## Troubleshooting
- If answers are missing, check your document upload and API key.
- For PDF errors, try DOCX/TXT or use OCR.

## Author
Venkata Suhas Boddu
