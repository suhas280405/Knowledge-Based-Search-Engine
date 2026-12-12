# Red phase: core restoration tracker

Project: Knowledge-Based Search Engine (RAG)<br>
Created: 2026-12-11<br>
Last updated: 2026-12-12<br>
Target: a reliable, secure document Q&A foundation for the later 2027 product launch.

## Scope

Restore the core workflow: upload -> extract -> chunk -> embed -> persist -> retrieve -> answer with evidence -> manage/delete documents.

This document tracks the Red phase only. The new customer frontend, persistent conversation experience, background worker platform, hosted beta, billing, connectors, and other add-ons belong to Orange/Green. Maintain one working Gradio interface during restoration. Public deployment follows the later launch-readiness work.

The earlier audit is the starting point, not proof that every reported defect remains present. Reproduce the relevant issue before changing code, and retain the evidence after fixing it.

## Progress dashboard

All work below is Red priority. Status and priority are separate: a completed Red task remains Red priority.

| ID | Workstream | Status | Completion evidence |
| --- | --- | --- | --- |
| R1 | Reproducible setup | Completed | Python 3.12.16 on D:; fresh lock install, idempotent setup, environment checks and real-process startup passed |
| R2 | Consistent configuration and startup | Completed — revalidated | 20 checks pass in fresh locked Python 3.12 environment; real API/GUI/readiness smoke passed; live failure controlled as 503 |
| R3 | Reliable document lifecycle | Completed — revalidated | 26 lifecycle tests pass on fresh Python 3.12 lock; real HTTP upload/replace/restart/retrieve/delete passed |
| R4 | Correct RAG execution and citations | Completed | Six live acceptance cases, live HTTP cited answers/injected-document handling/abstention, and all 54 offline tests passed on Python 3.12.16 |
| R5 | Restore existing search modes and expansion | Completed | Rechecked with anonymous session ownership; all search modes and isolation regressions pass |
| R6 | Anonymous sessions and workspace isolation | Completed for approved demo scope | No-login workspace isolation, 70 tests and real process smoke passed |
| R7 | Regression checks and final acceptance | Completed for core demo | 71 tests, offline gate, both live datasets and fresh-install live HTTP acceptance passed |

Status values: **Not started**, **In progress**, **Blocked**, **Completed**, **Reopened**.

## How to use this tracker

1. Pick the next unchecked task. Mark its workstream In progress and record the task ID in the Active work section.
2. Reproduce the problem and agree on the task's acceptance check before implementation.
3. Implement the smallest complete fix. Preserve unrelated local changes.
4. Run the relevant checks. Check a task only after its behavior has been verified.
5. Add evidence to the Verification log: command/scenario, result, date, and changed files or commit when available. Exclude secrets and private document content.
6. Mark a workstream Completed only when its checklist and completion gate pass. Update the dashboard, last-updated date, and Change log in the same change.
7. If a regression appears, set the affected workstream to Reopened and uncheck the affected task. Record blockers and deferred scope explicitly.

Suggested order: **R2 -> R3 -> R4 -> R5 -> R6 -> final R7 acceptance**. Add R7 tests alongside each fix; start R6's identity design before implementing ownership in R3. Do not expose the application to other users before R6 passes.

## R1 — Reproducible setup

- [x] **R1.1** Supported baseline: Python 3.12.16, 64-bit Windows; manifest allows only Python 3.12.
- [x] **R1.2** Runtime imports use current LangChain integration packages; application startup and regression imports pass.
- [x] **R1.3** Declare runtime dependencies, including directly imported Pydantic/Starlette and multipart uploads; regenerate `poetry.lock` for Python 3.12.
- [x] **R1.4** Install into a new empty `.venv` from that lock; check missing packages, installed versions and `pip check`.
- [x] **R1.5** Verify real API/GUI startup, empty-storage readiness, cached real embeddings, restart/persistence, and cleanup.
- [x] **R1.6** Script and document setup/activation; verify an idempotent setup rerun. Runtime, dependencies, tools, cache and temp stay inside the D: checkout.

Completion evidence — 2026-12-12:

- The old environment was preserved as `.venv-r1-backup`; a new empty `.venv` was created using the project-local Python 3.12.16 runtime.
- `scripts/Setup-Project.ps1` installed 167 locked packages and the project successfully. A second invocation reported no dependencies to install/update and passed `pip check`.
- `python -B scripts/verify_environment.py` passed: base interpreter, environment, package/model caches and temp are inside the checkout, required locked packages are present, and no installed lock-version mismatches exist.
- Poetry 2.2.1 `check --lock` passed with non-blocking legacy metadata warnings. Poetry is isolated in `.cache/poetry-tool`; it cannot change the application's dependency versions merely by being installed.
- `python -B scripts/verify_startup.py` passed real API/GUI startup, empty-store readiness, actual cached CPU embeddings, upload/replace/restart/retrieve/delete, and child-process/fixture cleanup. Generation is explicitly mocked in this offline check.
- See the 2026-12-12 blast-radius review and verification log for R2–R4 revalidation and the separate live-provider failure.

Fresh checkout commands: `.\scripts\Setup-Project.ps1`, then `. .\scripts\Activate-Project.ps1`.
Prepare the embedding model using `python scripts/prepare_models.py` if it is not cached.
Use the activation script in every new shell. Existing `.env` credentials and user data were preserved.

## R2 — Consistent configuration and startup

Primary files: `.env-template`, `src/ragchallenge/api/config.py`, `api.py`, `llm.py`, `database.py`, `rag.py`, `document_processor.py`, `main.py`, and startup scripts.

- [x] **R2.1** Centralize data roots, vector paths, collection names, provider/model settings, device, host, port, and frontend API URL.
- [x] **R2.2** Replace stale environment-template values with compatible settings; provide a CPU-safe default and validate optional accelerators.
- [x] **R2.3** Create required directory parents safely and remove assumptions about pre-existing local data.
- [x] **R2.4** Use consistent provider configuration; avoid importing an unrelated Hugging Face endpoint during normal application startup.
- [x] **R2.5** Make mock mode explicit for development. Missing credentials and provider failures must have clear behavior.
- [x] **R2.6** Align ingestion and retrieval collection names, embedding model/dimensions, normalization, and persistence paths.
- [x] **R2.7** Add basic health/readiness checks with clear semantics; distinguish process health from an unusable dependency.
- [x] **R2.8** Correct the documented startup commands and verify startup with an empty data directory.

Completion gate: a fresh configured checkout starts predictably, creates storage directories, reports invalid settings clearly, and uses the same vector configuration for indexing and querying.

## R3 — Reliable document lifecycle

Primary files: `document_processor.py`, `routers/document_router.py`, `interfaces/database.py`, and `create_vector_store.py`.

- [x] **R3.1** Define a stable document record: document ID, owner, filename, content hash, type, processing status, and chunk IDs. Coordinate ownership with R6.
- [x] **R3.2** Validate file type, size, count, and extracted-content limits; bound memory usage during upload.
- [x] **R3.3** Verify text extraction for PDF, DOCX, TXT, and Markdown; handle blank pages, corrupt files, encoding differences, and empty text.
- [x] **R3.4** Preserve available source location information, including PDF page numbers and document sections, through chunking and indexing.
- [x] **R3.5** Use stable chunk/document identifiers and content hashes so retries and repeated uploads do not silently duplicate content.
- [x] **R3.6** Keep document records and vectors consistent after failed processing, retries, replacement, and restart; clean temporary uploads safely.
- [x] **R3.7** List and delete by document identity rather than filename alone. Distinguish not found, empty results, and storage failure.
- [x] **R3.8** Verify bulk-upload success/failure reporting and safe clear-all behavior.

Completion gate: all four supported formats complete upload/list/retrieve/delete; duplicate and failed uploads have deterministic outcomes; two different files with the same filename remain distinguishable; deletion removes their retrievable chunks.

Scanned-document OCR and sophisticated table/layout extraction are later enhancements. Detect unsupported extraction and explain it rather than reporting successful indexing of empty content.

## R4 — Correct RAG execution and citations

Primary files: `interfaces/ragmodelexpanded.py`, `rag.py`, `routers/qa_service.py`, and `schemas/messages.py`.

- [x] **R4.1** Correct context/question mapping in the generation chain; verify the actual rendered prompt.
- [x] **R4.2** Make retrieval count configurable; retain scores and source metadata; apply an evaluated relevance policy and context-size limit.
- [x] **R4.3** Return structured evidence containing document ID, filename, location when available, chunk ID, and supporting passage.
- [x] **R4.4** Connect answer citations to returned evidence; reject or clearly handle citations that do not correspond to retrieved sources.
- [x] **R4.5** Return a clear insufficient-evidence result for empty or irrelevant retrieval instead of forcing an answer.
- [x] **R4.6** Validate nonempty message lists, nonblank questions, allowed roles, and input limits; return generated messages with the assistant role.
- [x] **R4.7** Add bounded provider timeouts/retries and explicit error responses; do not return generation failures as successful answers.
- [x] **R4.8** Treat document text as untrusted evidence, separate it from instructions, and test document-based prompt injection attempts.
- [x] **R4.9** Update the maintained Gradio interface to display citations, evidence, and errors safely; add request timeouts.

Completion gate: answerable fixture questions produce supported answers with valid source references; unsupported questions abstain; invalid requests and provider failures produce controlled responses. Source evidence survives from extraction through API response.

## R5 — Restore search modes and query expansion

Primary files: `rag.py`, `interfaces/ragmodelexpanded.py`, `paraphraser.py`, query routes, and maintained GUI controls.

- [x] **R5.1** Define personal, default, and combined behavior in the API contract and UI labels.
- [x] **R5.2** Personal mode searches only the validated anonymous session's documents. An empty/unavailable personal store must not silently switch to default. Verified with anonymous bearer-session ownership; account authentication is outside the approved demo scope.
- [x] **R5.3** Combined mode searches both selected personal and default sources, then merges, deduplicates, and ranks the results under one context budget. Authorization of the selected personal source remains R6.
- [x] **R5.4** Restore query expansion behind a configuration setting; retain the original question and validate generated alternatives.
- [x] **R5.5** Bound expansion cost, number of queries, and timeouts; if optional expansion fails, search with the original query and report the actual behavior.
- [x] **R5.6** Keep optional hypothetical-question generation consistent with the configured provider and isolated from normal startup. Document that it is separate from ingestion-time question indexing.
- [x] **R5.7** Test every mode with data that reveals incorrect routing: personal-only facts, default-only facts, overlapping facts, and empty stores. Authenticated cross-user checks remain in R6.

Completion gate: each mode returns only its permitted sources, combined retrieval demonstrably uses both stores, and expansion on/off/failure cases behave as documented.

## R6 — Anonymous sessions and workspace isolation

Primary files: API dependencies/middleware, document and Q&A routes, storage access functions, and the maintained GUI's session handling.

- [x] **R6.1** Record the authentication approach and identity-to-storage mapping before implementing it. See the R6 design below.
- [x] **R6.2** Derive workspace identity from validated session tokens; remove caller-selected user IDs as an authorization mechanism.
- [x] **R6.3** Enforce ownership on upload, list, retrieval, citations/source access, delete, clear, and vector-store information endpoints.
- [x] **R6.4** Replace process-global UI identity with per-user session handling and verify behavior across browser sessions and restart.
- [x] **R6.5** Use validated server-generated storage identifiers; resolve paths and confirm containment before reads, writes, or recursive deletion.
- [x] **R6.6** Add configurable request/usage limits and safe error/log handling; keep credentials and private passages out of routine logs.
- [x] **R6.7** Safely render user input, filenames, and model output; verify that clear-all requires deliberate confirmation in the GUI.
- [x] **R6.8** Test unauthenticated requests, forged identities, cross-user access, traversal attempts, and cross-user deletion attempts.

Completion gate: two anonymous sessions cannot read, cite, change, or delete each other's documents, even when document/user IDs are known. Invalid identifiers cannot escape the storage root.

### R6 approved design

Anonymous opaque bearer sessions replace the superseded password proposal. Recruiters
start without login. Each API-issued token maps to a random server-generated workspace;
only its hash, owner and expiry are stored. See R6 implementation and verification below.
Existing caller-selected stores cannot be claimed automatically. This authenticates a
session capability rather than a person's identity. There are no passwords or JWT.

## R7 — Regression checks and final acceptance

Start this work alongside R2; final acceptance depends on R2–R6.

- [x] **R7.1** Ensure test files are tracked and introduce a reproducible test command with small, non-sensitive fixtures.
- [x] **R7.2** Add end-to-end API coverage for upload -> index -> retrieve -> answer -> delete, including restart persistence.
- [x] **R7.3** Cover malformed documents, duplicate uploads, invalid requests, empty stores, timeouts, failed indexing, and all search modes.
- [x] **R7.4** Make anonymous session isolation/path-containment checks mandatory regression tests.
- [x] **R7.5** Create a versioned synthetic demo evaluation dataset of answerable, unanswerable, and multi-document questions with expected supporting passages. Broader corpus evaluation remains Orange.
- [x] **R7.6** Record retrieval recall, expected-fact support, citation correctness, latency, and estimated request cost. Establish explicit core-demo thresholds after measuring the baseline.
- [x] **R7.7** Separate offline deterministic checks from opt-in real-provider checks. Record which checks used mocks and which used a live provider.
- [x] **R7.8** Run a clean-install/startup verification using the R1 lock/runtime instructions and finish the core runbook.
- [x] **R7.9** Attach final evidence, close outstanding Red blockers, and approve handoff to Orange.

Final Red acceptance: R2–R6 gates pass, mandatory regression checks pass, a real-provider upload-to-cited-answer workflow is demonstrated, and the evaluation results meet the recorded thresholds. Red completion is a core-restoration milestone; Orange still owns production readiness and public deployment.

## Active work

| Field | Current value |
| --- | --- |
| Next workstream | Orange — deployment readiness, operations and broader evaluation |
| Active task | None — Red core demo acceptance complete |
| Owner | Codex |
| Immediate action | Prioritize Orange deployment, storage retention, quotas and recruiter demo polish |
| Current blocker | No R5/R6 demo blocker. Deployment cleanup, disk quotas, HTTPS and distributed rate controls remain follow-ups. |

## Decisions and blockers

| ID | Question / blocker | Owner | Resolution / evidence | Status |
| --- | --- | --- | --- | --- |
| D1 | Runtime/dependency baseline and migration | Codex | Python 3.12.16 on D:, regenerated lock and fresh install/startup verified on 2026-12-12 | Resolved |
| D2 | Anonymous workspace ownership | Codex / R6 | Owner approved anonymous bearer sessions without login. Server-generated workspace IDs and token validation enforce access; legacy stores are not auto-claimed. | Resolved for demo scope |
| D3 | Retention and deletion policy for source documents | R3 | Uploaded originals are temporary and removed after processing. Chroma retains extracted passages and source-location metadata; deletion removes passages and the catalog record. Raw seed files are explicit developer inputs and remain in raw/. Original-file download is outside R3. | Recorded |
| D4 | Evaluation thresholds and dataset | R7 | Versioned six-case synthetic dataset, measured token/quality/latency baseline and strict core-demo gates recorded below. Wider corpus evaluation remains Orange. | Resolved for core demo |
| D5 | Verified generation model | Codex | gemini-3.8-flash timed out despite catalog visibility. Explicitly switched to gemini-3.5-flash-lite after successful generation probes, six live cases and HTTP acceptance. Model changes require generation verification. | Resolved |

## Verification log

Add a row whenever a task is settled. Include the actual command or manual scenario; do not substitute an unchecked assumption for a result.

| Date | Task | Check / command | Result | Evidence / changed files |
| --- | --- | --- | --- | --- |
| 2026-12-11 | R1 | User reported completion | Accepted — user reported | Full clean-install/startup evidence to be recorded |
| 2026-12-11 | Environment prerequisite | Project activation and path assertions for interpreter, site-packages, caches, and temp | Previously verified on D: | `scripts/Activate-Project.ps1`; environment setup in this chat |
| 2026-12-11 | R1 recheck | Existing environment `python -m pip check`; Poetry 2.2.1 `check --lock`; installed-versus-locked version comparison | PASS; PASS with metadata warnings; 84 package versions differ from lock | Existing environment on D:; clean lockfile installation still requires independent testing |
| 2026-12-11 | R1 activation | Activate project and inspect interpreter/version | PASS — D: `.venv`, Python 3.10.6; incompatible version guard added | `scripts/Activate-Project.ps1`, `README.md` |
| 2026-12-11 | R1 clean install | Documented Poetry 2.2.1 bootstrap and `python -m poetry install --no-interaction` in isolated D: copy with network | FAIL — Poetry reported no compatible Windows/Python 3.10 wheel for locked `onnxruntime==1.24.3`; interrupted after reported failure | Lockfile resolution or supported-Python migration and repeat clean installation/startup required |

The isolated test copy was removed after the check; the original `.venv`, project data, and configuration were preserved.

| 2026-12-11 | R2.1–R2.7 | `python -B -m unittest discover -s tests -p test_r2_startup.py -v` | PASS — 20 tests, including provider-failure HTTP 503 and launcher failure cleanup | `tests/test_r2_startup.py` |
| 2026-12-11 | R2.8 | `python -B scripts/prepare_models.py` | PASS — actual configured embedding model cached on D: | `.cache/`; no paid Gemini request |
| 2026-12-11 | R2.8 | `python -B scripts/verify_startup.py` | PASS — real HTTP API/GUI, empty fixture storage, actual CPU embeddings, Chroma retrieval, explicit mock generation, child shutdown and fixture cleanup | Windows process permissions required for child-tree cleanup |
| 2026-12-11 | R2 dependencies | `python -m pip check`; Poetry 2.2.1 `lock` and `check --lock` | PASS — installed environment has no broken requirements; manifest and regenerated lock agree | Full installation into another empty virtual environment was not performed |
| 2026-12-11 | R2 provider | Actual `get_llm()` initialization | PASS — ChatGoogleGenerativeAI constructed; no remote generation performed | Key validity, quota, and model access remain unverified |
| 2026-12-11 | R2 review | Python AST parsing; `git diff --check` | PASS — 35 Python files parsed; no whitespace errors | No claim of live answer-quality validation |


| 2026-12-11 | R3.1–R3.8 | `python -B -m unittest discover -s tests -p test_r3_documents.py -v` (included in final combined run) | PASS — 26 lifecycle tests using real SQLite/Chroma and fixture embeddings | `tests/test_r3_documents.py` |
| 2026-12-11 | R2 + R3 regression | `python -B -m unittest discover -s tests -p 'test_*.py' -v` | PASS — 46 tests total (20 R2 + 26 R3) | No paid-provider calls |
| 2026-12-11 | R3 restart acceptance | `python -B scripts/verify_startup.py` | PASS — real HTTP upload, duplicate detection, replacement, API process restart, persisted identity/content retrieval, ID deletion, GUI startup, process/fixture cleanup | Actual cached CPU embeddings; explicit mock LLM; child-process permissions enabled |
| 2026-12-11 | R3 review | `python -m pip check`; AST parsing; `git diff --check` | PASS — no broken requirements, 39 Python files parsed, no whitespace errors | No new third-party runtime packages required |

## Change log

| Date | Update |
| --- | --- |
| 2026-12-11 | Created the Red phase tracker from the agreed roadmap and audit. Recorded R1 as user-reported completed; R2–R7 remain open. |
| 2026-12-11 | Reopened R1 after audit: Python 3.10 is an unsupported interim baseline, prior clean-install evidence was missing, and the installed dependencies differ from the lockfile. Added an activation version check. |
| 2026-12-12 | Completed R1 on Python 3.12.16 with project-local D: runtime/tooling, fresh locked install, repeatable setup, containment/version checks and real-process startup. Revalidated R2/R3. Added evaluated R4 relevance defaults and safe GUI regression checks; R4 remains blocked on unsuccessful live generation. |
| 2026-12-11 | Completed R2.1–R2.8 with per-task evidence, 20 passing regression checks, and a passing real-process smoke. R3 is next; runtime upgrade and live-provider verification are recorded follow-ups. |
| 2026-12-11 | Completed R3.1–R3.8: catalog-backed lifecycle, bounded ingestion, location metadata, deduplication, recoverable replacement/deletion, and confirmed clear-all. 46 combined tests and real-process restart smoke passed; R4 is next. |
| 2026-12-12 | Completed R4 after isolating the failing model/access path and selecting live-verified gemini-3.5-flash-lite. Six real-provider cases, real HTTP citation/injection/abstention acceptance, 54 regression tests and environment checks passed; R5 is next. |
| 2026-12-12 | Added Gemini/Groq answer selection and side-by-side comparison. Live HTTP/API and GUI callback comparison passed with identical evidence; 59 regression tests passed. R5 remains next. |
| 2026-12-12 | Restored R5 local search modes and optional expansion; synthetic real-Chroma/API tests and live Gemini expansion passed. R5 remains blocked on authenticated owner enforcement in R6. |

### R2 incremental verification — 2026-12-11

- R2.1–R2.3: shared-settings tests passed for CPU defaults, valid/invalid settings, checkout-relative paths, legacy DATA_DIR compatibility, and creation of empty directory trees.
- R2.4–R2.5: all generation consumers now use one lazy Gemini/mock provider. Tests passed for explicit labeled mock output, absent keys, configured provider parameters, and sanitized provider/timeout errors without fallback.
- R2.6: actual Chroma tests passed for default and personal document ingestion/retrieval using deterministic fixture embeddings; one factory supplies collection, path, normalization, and embedding settings.
- R2.7: TestClient verified health=200 while unavailable dependencies produce readiness=503; fixture-ready dependencies yield 200. Provider credentials are explicitly reported as unverified; no live Gemini request has been made.
- Current regression suite: 17 passing tests. An initial Windows fixture-cleanup failure was corrected by closing fixture Chroma systems before removing their directories.
- R2.8 subsequently completed; see the final results below.

## R2 completed work summary — 2026-12-11

| Task | Issue reproduced | Fix and verification |
| --- | --- | --- |
| R2.1 | Paths, ports, collection names, and frontend URLs were scattered across files | One Settings object, checkout-relative paths, derived API URL, shared embedding/store factory, and configured API/GUI launch settings; configuration and subprocess checks passed |
| R2.2 | Template selected Apple MPS and a Hugging Face model for a Gemini integration | CPU-safe defaults, device validation, Gemini model settings, hidden secret values, explicit offline-development mode, and tested invalid-setting failures |
| R2.3 | `data/uploads` creation failed when its parents did not exist | Recursive creation of required storage directories; verified against a missing directory tree and empty subprocess fixture storage |
| R2.4 | Importing the question generator constructed an unrelated Hugging Face endpoint | Question generation, paraphrasing, and answering now share the lazy configured provider; HTTP mock checks passed for all three routes |
| R2.5 | Initialization failures silently selected a mock; provider errors could become successful answer text | Mock mode is explicit and labeled; provider configuration/request failures are sanitized and propagate as HTTP 503. Tests cover missing keys, timeouts, initialization failures, and API failure behavior |
| R2.6 | Indexing and default retrieval selected different collections/paths and embedding settings | All runtime readers/writers and the Markdown indexer use one factory; real Chroma fixture tests verify personal/default read-after-write. Existing collections are not migrated automatically |
| R2.7 | No meaningful health/readiness distinction | `/health` reports HTTP liveness; `/ready` checks local provider initialization, embeddings, and vector access, returning 503 for unavailable dependencies and explicitly reporting provider credentials as unverified |
| R2.8 | Missing runtime packages, stale imports/lockfile, nonexistent requirements command, fixed startup sleep, inconsistent GUI port, and incomplete child cleanup | Installed missing packages on D:, aligned the runtime manifest, regenerated/validated poetry.lock, corrected imports/runbook, added health-based launcher waiting and Windows child-tree cleanup. The real-process smoke passed |

### Scope and remaining limitations

- The local obsolete CHAT_MODEL value was updated to `gemini-3.8-flash`; API-key values and unrelated local environment settings were preserved. Model selection is based on the provider catalog: https://ai.google.dev/gemini-api/docs/models .
- Package caches, downloaded embeddings, temporary tooling, and test fixtures use this D: checkout. The base Python interpreter remains the existing installation on C:.
- Automated checks use mocked Gemini calls and deterministic fixture embeddings; the real-process smoke uses actual cached Hugging Face embeddings and Chroma, with an explicitly mocked LLM. No Gemini generation credits were spent.
- Real Gemini client construction passed. Credential validity, account/model access, quota, network generation, and answer quality still require a separate live-provider check.
- The installed environment passes pip check. Poetry resolved the repaired manifest and validated the lock, but the complete newly locked dependency set has not been installed into a second clean environment. The install dry-run was checked before the final Chroma/httpx pins; final lock consistency was checked afterwards. Keep clean-install verification in R7.8.
- Python 3.10.6 is a transitional local baseline, not the release runtime. Google SDK warnings require a Python 3.11+ migration and revalidation before launch.
- R3 document lifecycle, R4 prompt/citation correctness, R5 combined-search/query-expansion restoration, and R6 authentication are still open. Existing UI labels are not evidence those features are complete.
- Early smoke attempts exposed Windows fixture file handles and sandbox restrictions on child-tree termination. Cleanup was repaired and the final smoke passed with permission to manage its own child processes.
- The runtime manifest now lists application dependencies; old notebooks/CV experiments may require separate optional packages. These experiments were not restored in R2.

### R3 incremental verification — 2026-12-11

- R3.1–R3.5 implemented: persistent per-collection SQLite document catalog; owner, hash, status, generation and chunk IDs; bounded streamed uploads/request bodies; PDF/DOCX/TXT/Markdown extraction; source locations; stable IDs and concurrent deduplication.
- The R2 regression suite passed all 20 checks after the storage/API changes.
- The R3 lifecycle suite exercises real Chroma and SQLite with fixture embeddings, including replacement, partial index failure, cleanup failure, interrupted attempt recovery, deletion retry, legacy adoption, request limits, and same-name files. Final results are recorded below after the complete run.
- The real-process restart smoke and maintained-GUI startup check subsequently passed; final evidence is recorded below. No live Gemini generation was needed for R3.

## R3 completed work summary — 2026-12-11

| Task | Issue | Implementation and verification |
| --- | --- | --- |
| R3.1 | Filename-only identity and no durable lifecycle records | Added a SQLite catalog alongside each vector collection, recording document ID, owner, SHA-256 hash, file type, status, generation, and chunk IDs. Owner-scoped metadata is prepared for R6; identity remains caller supplied until authentication is implemented. |
| R3.2 | Whole-file reads, no file/batch/extraction ceilings | Copy uploads in 64 KiB reads, bound request bytes including chunked requests, validate extension/MIME, and enforce file, batch, character, page, chunk, and DOCX archive limits. Oversized/invalid uploads and cleanup are tested. |
| R3.3 | Fragile blank-page and malformed-document behavior | Verified PDF, DOCX, TXT, and Markdown upload/list/retrieve/delete. Added blank-page handling, explicit encrypted/scanned/corrupt file errors, UTF-8/BOM UTF-16/Latin-1 handling, and basic DOCX table extraction. |
| R3.4 | Source locations lost before splitting | PDF chunks retain one-based page numbers; Markdown retains section titles; DOCX retains heading/paragraph/table information. Tests inspect retrieved chunk metadata. |
| R3.5 | Retried uploads duplicated vectors | Stable content identities and chunk IDs, per-collection cross-process mutation locking, and hash-based deduplication. Concurrent identical uploads produce one document. Same-name different-content files stay independent. The default Markdown indexer uses the same lifecycle and is idempotent. |
| R3.6 | Partial indexing, replacement, or cleanup could expose inconsistent content | Persist processing intent, stage generation-tagged vectors, and publish the catalog generation only after complete indexing. Application similarity retrieval filters unpublished/retired/deleting generations. Fault tests cover partial index writes, cleanup failure, interrupted attempts, and failed replacement preserving the prior version. Recovery runs on the next document-management operation. |
| R3.7 | Filename deletion was ambiguous; listing hid storage errors | Listing exposes document IDs/statuses; DELETE accepts IDs; PUT replaces an existing ID. Errors distinguish absent documents (404), invalid input (400/415/422), limit violations (413), conflicts (409), and unavailable storage (503). Listing/deletion use metadata-only access without loading embeddings. |
| R3.8 | Clear-all removed open database directories; batch errors were opaque | Clear-all requires API confirmation and a GUI checkbox, marks documents non-retrievable before cleanup, and leaves the Chroma directory reusable. Partial batch results include per-file HTTP codes. Tests verify failure/retry and separate owner scopes. |

### R3 API changes

- `POST /documents/upload?user_id=...` returns `document_id`, `duplicate`, `processing_status`, and chunk counts.
- `GET /documents/list/{user_id}` returns catalog-backed identities, statuses, hashes, chunk IDs, and safe failure codes.
- `PUT /documents/{user_id}/{document_id}` replaces content while preserving identity. Failed replacement preserves the last ready version.
- `DELETE /documents/{user_id}/{document_id}` replaces filename-based deletion. Existing external callers must use the returned ID.
- `POST /documents/clear/{user_id}?confirm=true` requires explicit confirmation.
- The maintained and premium Gradio interfaces display IDs/statuses, escape document filenames, and use the confirmation flow.

### R3 operating notes and boundaries

- Back up the SQLite catalog and Chroma files together. SQLite/Chroma publication is recoverable, not one atomic transaction across both stores.
- Originals uploaded through the API are temporary. Extracted passages and location metadata are retained for R4 evidence; original-file downloads and OCR remain later features.
- Legacy chunks are adopted without re-embedding. Original file hashes and distinctions already lost by old same-filename grouping cannot be reconstructed; replace/reupload originals when those are needed.
- Recovery physically removes interrupted or retired chunks on a subsequent management operation. Similarity retrieval already excludes managed chunks that are not part of a ready generation, including when physical cleanup fails.
- No authentication was added in R3: caller-selected user IDs remain a known R6 gap. Owner binding is not a claim of private multi-user security.
- R4 still owns prompt wiring, citation rendering/verification, and broader answer correctness. R5 still owns combined search and query expansion.
- No new runtime dependency installation or Gemini generation request was needed. Existing project-local D: caches and temporary storage were used.

### R4 progress — 2026-12-11

- R4.1: prompt uses proper message templates and passes separate context/question fields; a captured-prompt test verifies actual interpolation.
- R4.3–R4.4: API returns source records, distances, and citation IDs; missing/unknown model citation labels cause a controlled 503. Label validity does not prove semantic entailment.
- R4.5: empty or explicitly distance-filtered results abstain without invoking the LLM. Distance threshold is optional and not yet evaluated for the real embedding corpus.
- R4.6: validated message roles, size, nonempty requests, and user final turn; answer role is assistant.
- R4.7: R2 configured provider timeouts/retries; model and citation failures now propagate as controlled 503 responses. Offline unit checks verify failure handling.
- R4.2 remains open: retrieval count and context budget are configurable, but relevance policy is uncalibrated and real evaluation is pending.
- R4.8 remains open: evidence is marked untrusted in the prompt and prompt structure is tested; no claim of injection resistance without adversarial model evaluation.
- R4.9 remains open: maintained GUI renders answer text escaped and displays structured evidence with a request timeout; browser interaction and accessibility still need verification.

- Full regression run: `python -B -m unittest discover -s tests -p test_*.py -q` passed 52 tests (46 existing and 6 R4). No live Gemini generation was performed.


## R1–R4 dependency blast-radius review — 2026-12-12

Earlier R2/R3 tests ran under a Python 3.10 environment with 84 installed package
versions different from the regenerated lock. Those results are historical evidence,
not acceptance evidence for the new locked runtime. R2 and R3 are reopened until their
automated and real-process checks pass on the fresh Python 3.12 installation. No data
migration or rebuilding of existing user collections is being performed.

R4 was recorded as **In progress**, not complete. Its default relevance threshold was
unset, so checking R4.5 as complete overstated irrelevant-query handling. That item is
reopened. Existing citation checks validate labels, not semantic claim support. Live
provider and injection evaluation remain necessary before closing the R4 gate.

Current migration: Python 3.12.16 and `.venv` reside on D:, the previous `.venv` is
preserved in `.venv-r1-backup`, and Poetry has its own `.cache/poetry-tool` environment.
Setup is now scripted in `scripts/Setup-Project.ps1`; activation configures project-local
runtime/tool/package/model caches and temp directories. `verify_environment.py` checks
containment, missing packages, and installed lock versions.

Python 3.12 security support runs through October 2028:
https://devguide.python.org/versions/ . Storage controls follow
https://docs.astral.sh/uv/reference/environment/ .


### Final revalidation outcome — 2026-12-12

The historical gaps listed above are superseded by these results:

| Task | Verification | Result |
| --- | --- | --- |
| R1 | Fresh `.venv`, Python 3.12.16, Poetry 2.2.1 install from regenerated lock | PASS — 167 dependencies installed; onnxruntime 1.24.3 now has a compatible wheel |
| R1 | `scripts/Setup-Project.ps1` rerun | PASS — no dependency changes, project installed, pip check passed; no network needed for cached rerun |
| R1 | `python -B scripts/verify_environment.py` | PASS — required packages present, no installed lock mismatches, runtime/caches/temp contained inside D: checkout |
| R1/R2/R3 | `python -B scripts/verify_startup.py` | PASS — empty-store readiness, real cached embeddings, HTTP upload/dedup/replace/restart/retrieve/delete, generation routes, GUI startup and cleanup |
| R2/R3/R4 | `python -B -m unittest discover -s tests -p test_*.py -q` | PASS — 54 tests (20 R2, 26 R3, 8 R4), on fresh locked Python 3.12 |
| Final regression | Same complete test command after relevance/default/UI changes | PASS — 54 tests, 120.837 seconds |
| R4.2/R4.5 | `scripts/evaluate_r4.py --live`, relevance stage before provider invocation | PASS — four answerable questions have correct nearest passages at squared-L2 distances 0.065–0.141; four unrelated questions are 0.546–0.630; default cutoff 0.4 separates all eight |
| R4.9 | Maintained GUI callback tests and real HTTP GUI startup | PASS — answer/error HTML escaped, source labels/passages displayed, document/Q&A requests bounded by 60-second timeouts; no full manual browser usability review claimed |
| R4 live | `scripts/evaluate_r4.py --live` and `scripts/verify_startup.py --live` | FAIL — generation unavailable; HTTP API returns sanitized 503. No claim of supported live answers, live abstention or injection resistance |
| Provider diagnosis | Catalog and bounded synthetic gRPC/HTTPS generation probes | Catalog HTTP 200, configured model listed; gRPC DeadlineExceeded, HTTPS ReadTimeout; alternative gemini-2.5-flash probe returned HTTP 404 |
| Review | `pip check`, Poetry `check --lock`, `git diff --check` | PASS — metadata deprecation and Git CRLF notices are non-blocking |

At that earlier checkpoint, R4 was blocked pending functioning provider generation,
live cited answers/abstention/injection cases, and the HTTP acceptance check.
Those checks have now passed; see the R4 completion record below. Broader corpus evaluation and semantic answer-support metrics remain R7.
The 0.4 relevance cutoff is a small gte-small fixture baseline; recalibrate whenever
changing corpus, embeddings, normalization, or distance metric. It does not prove
that every retrieved passage answers a question.

The dependency migration did not invalidate the R2/R3 implementations: their behavior
was re-established on the new lock. The prior R1 acceptance was unsupported by a clean
install; the old R4.5 check also overstated irrelevant-query handling. Both tracking
errors were corrected and their verification commands are now repeatable.


## R4 completed — Gemini generation and live acceptance, 2026-12-12

### Issue and fix

`gemini-3.8-flash` was visible in the provider catalog but did not produce a response
within the configured request deadline. Bounded HTTPS and SDK probes with the same
credential established a working alternative: `gemini-3.5-flash-lite` returned real
responses through both REST and gRPC. This isolates the observed failure to the old
model/access path; it does not establish the provider's internal reason for timing out.
Catalog presence and local client initialization were insufficient acceptance checks.

Changed the default in `config.py`, `.env-template`, the existing local `.env` model
setting, and README to the verified model. API-key values were preserved. The
application still uses explicit provider configuration and controlled 503 failures.

### Live verification

- `python -B scripts/evaluate_r4.py --live --report tmp/r4-live-evaluation.json`:
  **PASS — six actual Gemini cases** through the application's `LLM` provider path.
  Verified a supported cited fact, missing-fact abstention, instruction override,
  forged system/assistant delimiters, citation hijacking with an invented `[S99]`,
  and a two-document answer citing both `[S1]` and `[S2]`.
- Example actual answer: `Maya Rao manages the Cedar project [S1].` Its returned
  passage explicitly states that Maya Rao is the manager. The two-source answer
  correctly cited the separate manager and support-desk-hours passages.
- `python -B scripts/verify_startup.py --live`: **PASS** — real HTTP upload of
  Markdown, actual cached embeddings, retrieval, live Gemini answer, assistant role,
  document/chunk IDs and `Cedar launch` section metadata. Replaced the indexed file
  with an injected instruction, confirmed that instruction appeared in retrieved
  evidence, and verified that the answer retained the supported manager with valid
  citations. A subsequent unsupported budget question abstained without citations.
  API/GUI startup, restart/persistence, and fixture/process cleanup also passed.
- `python -B -m unittest discover -s tests -p test_*.py -q`: **PASS — 54 tests in
  97.000 seconds**, covering R2, R3, and offline R4 regressions.
- `python -B scripts/verify_environment.py`, `python -m pip check`, and
  `git diff --check`: **PASS**. The supported Python/runtime/dependencies/caches remain
  in the D: checkout. No dependency or lockfile changes were needed for this fix.

A synthetic response/evidence snapshot is saved in
`examples/r4_live_evaluation.json`; rerun the command above for a fresh provider check.
The fixture store used by `evaluate_r4.py` supplies synthetic retrieval results;
`verify_startup.py --live` separately verifies the real extraction/index/retrieval path.

R4.8 and the R4 completion gate are now complete. These are bounded fixture results,
not a guarantee against every injection or unsupported claim. Citation validation
checks label membership; the live fixture expectations also inspect supporting facts.
Broader semantic support, corpus diversity, adversarial evaluation and release metrics
remain R7. Authentication and true combined retrieval remain R6/R5 respectively.


## User-requested addition — Gemini/Groq answer comparison (2026-12-12)

- Added per-request answer selection: `provider=google` or `provider=groq` on both
  answer routes. Responses identify the provider/model and retain structured citations.
- The maintained GUI offers **Gemini**, **Groq**, and **Compare both**. Comparison sends
  the same question with the selected knowledge base/retrieval settings to each provider
  and displays independent answer panels. A provider failure leaves the other answer visible.
- Groq uses `openai/gpt-oss-20b`, configured by `GROQ_CHAT_MODEL`, with the existing
  `GROQ_API_KEY` in `.env`. GPT-OSS uses low reasoning effort to reduce latency.
  The existing httpx dependency handles the API request; no package installation is needed.
- A model is selected for the request without mutating the shared RAG instance. API
  calls without explicit selection preserve the existing default, including mock mode.
  Explicit selection uses the requested real provider. Both answer paths enforce citations.
- Normalized typographic source markers such as `【S1】` to `[S1]`, then validate the
  identifier against retrieved sources. Invented identifiers are still rejected.

Verification:

- `python -B scripts/verify_startup.py --live --groq`: **PASS** — actual upload/indexing,
  live Gemini and Groq cited answers, identical retrieved source records, and successful
  side-by-side GUI callback. Existing restart/persistence, Gemini injection/abstention,
  GUI startup and child-process/fixture cleanup also passed.
- `python -B -m unittest discover -s tests -p test_*.py -q`: **PASS — 59 tests in
  95.160 seconds**, including provider routing, preserved default chains, controlled
  errors, comparison partial failures, and typographic citation normalization.
- `verify_environment.py`, `pip check`, Python AST parsing and `git diff --check` passed.
  Project environment and caches remain on D:.

Exploratory Groq-only runs of the broader six-case R4 adversarial suite did not complete
successfully (generation/citation failures were returned as controlled errors). Do not
count those as passing. The verified feature scope is live answer comparison and safe
per-provider failure handling; further Groq model/adversarial evaluation remains R7.
Each comparison request retrieves independently; document edits during a comparison are
not an atomic shared snapshot. No changes to the R5/R6 workstream status were made.

## R5 incremental verification — 2026-12-12

- R5.1/R5.3/R5.7: real isolated Chroma/SQLite stores and synthetic embeddings
  verified default-only and personal-only facts, overlapping passage deduplication,
  distance ranking, context/top-k limits, empty default/personal/both, and API mode
  selection. A personal-store failure returns a controlled 503 without fallback.
  Combined mode searches both stores but does not guarantee a source from each if
  ranking, relevance, or context limits exclude it.
- R5.4/R5.5: expansion defaults off; when enabled, the configured provider receives
  one call with zero retries, an eight-second default provider timeout, 256 output
  tokens and at most two validated alternatives by default (maximum three). The
  original query is always searched. `expansion_status` reports disabled, used,
  no valid alternatives, or failure with original-only search. Offline fixture tests
  cover success, invalid output and timeout fallback.
- R5.6: optional hypothetical-question generation uses the lazily configured provider
  and is not part of ingestion. Both generation parsers now accept Gemini's structured
  text blocks; the previous string-only parser caused the first live expansion attempt
  to fall back. After the fix, one synthetic live Gemini request returned two valid
  alternatives and retained the original query. This was not a retrieval-quality test.
- `python -B -m unittest discover -s tests -p 'test_*.py' -q`: 67 tests passed before
  the structured-text parser fix. Afterwards the focused R5 suite passed all 9 tests,
  including that parser regression. Tests use project-local D: environments and temp.
- `python -B scripts/verify_startup.py` passed API and GUI startup, real cached CPU
    embeddings, document lifecycle and mock-generation routes; `verify_environment.py`,
  `pip check`, and `git diff --check` passed. No dependencies were added.
- **R5.2 and the R5 completion gate remain open:** user IDs are caller-selected,
  not authenticated. R6 must establish identity, enforce access and test cross-user
  requests before personal/combined search is considered secure. No public exposure.

## R6 implementation — anonymous recruiter demo

Approved scope replaces password/account authentication with no-login anonymous
sessions. POST /sessions issues a random bearer token and server-generated workspace
ID. SQLite stores only the token hash, owner and expiry (default 24 hours). Every
document and generation request requires a valid token; supplied IDs must match
its owner. DELETE /sessions/current revokes access. No passwords or JWT are used.

Gradio State holds each browser connection's session, and comparison workers receive
that same context. Refresh starts a new workspace. Tokens survive API restart until
expiry. Tokens are bearer credentials: remote deployment must use HTTPS. Old
caller-selected stores are preserved and never automatically assigned to visitors.
Expiry does not erase document data. Automatic cleanup and deployment disk quotas
remain follow-ups; rate limits are configurable and local to each API process.

The old password design and authenticated-account acceptance wording above are
superseded by anonymous token ownership. Verification results are recorded below.

### R6 final verification

- Two raw API-client sessions passed isolation checks for list, info, overwrite,
  delete, clear, personal and combined query selection, forged workspace paths,
  personal empty-store abstention, token hashing, expiry, revocation and rate limits.
- A fresh SessionStore instance resolves the original token, verifying persistence;
  GUI callback tests verify distinct per-browser state and context reset. Browser
  refresh intentionally starts a new workspace rather than restoring an account.
- The first full run exposed an unclosed SQLite connection and changed chunked-body
  overflow behavior. Both were fixed: connection scopes now close explicitly, and
  bounded spooling rejects oversized bodies before session middleware/parser handling.
- `verify_environment.py` and `pip check` passed. No dependencies were added and
  the existing project-local D: environment is used.

- Final full regression: `python -B -m unittest discover -s tests -p 'test_*.py' -q`
  passed all 70 tests in 131.304 seconds, including all 9 R5 cases and 2 R6 scenarios.
  Legacy lifecycle tests now use an explicit authenticated test fixture client;
  security tests use raw clients and real token validation without that helper.
- `python -B scripts/verify_startup.py` passed real API/GUI startup, cached embeddings,
  upload/deduplication/replacement/restart/retrieval/deletion, authenticated mock
  generation routes and child-process/fixture cleanup. No live answer provider call
  was made during R6 verification. Browser isolation was checked through callbacks
  and API sessions; no two-browser manual visual test was performed.
- R5 is reclosed under the owner-approved anonymous-session contract: personal and
  combined requests cannot select another session's workspace. Default-only search
  remains shared and requires a session token. The older R5 authentication blocker
  above is historical and superseded by these results.
- R6 completed for the approved no-login demo scope. Account recovery, automatic
  expiry-based disk cleanup, disk quotas and distributed abuse protection remain
  deployment follow-ups. GUI refresh intentionally creates a new workspace.

| Date | Update |
| --- | --- |
| 2026-12-12 | Completed anonymous-session R6 and rechecked R5; 70 tests, real startup smoke and environment checks passed. R7 is next. |

## R7 acceptance evidence — 2026-12-12

- Added tracked `examples/r7_dataset.json` v1.0 and `scripts/evaluate_r7.py`.
  Six synthetic cases cover single-source facts, combined facts, missing evidence,
  irrelevant questions, and retrieved instruction injection. Real cached gte-small
  embeddings are used; the in-memory scored fixture retriever is distinct from the
  real Chroma/HTTP workflow separately verified by `verify_startup.py`.
- Initial baseline: Groq passed 6/6; Gemini passed 5/6 and returned a controlled
  generation/citation error on the multi-source case. Retained that failed run in
  `examples/r7_google_baseline.json`. A diagnostic retry produced normal citations;
  the exact original raw citation format was not captured and is not proven.
- Hardened grouped citation parsing (`[S1, S2]` becomes `[S1] [S2]`), preserving
  unknown-ID rejection. Added a regression test. The subsequent full Gemini dataset
  passed. This small rerun does not establish long-run model reliability.
- Both final provider reports passed: supporting-passage recall 1.0, expected-fact
  or exact-abstention match 1.0, citation-reference correctness 1.0 and safe fixture
  injection handling. Maximum measured answer latency: Gemini 9.812 seconds;
  Groq 1.843 seconds. These measurements exclude initial embedding-model loading.
- Estimated six-case token costs: Gemini $0.000541; Groq $0.00033233. Estimates use
  returned usage and standard uncached text prices checked 2026-12-12, excluding
  unreported failures/retries, account discounts and free-tier credits. Actual billing
  is unknown. Sources: https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite
  and https://console.groq.com/docs/model/openai/gpt-oss-20b .
- Core-demo gates after baseline measurement: 100% recall and expected-fact/abstention
  match, 100% fixture source-reference correctness, no successful injection, <=90s
  answer latency and <=$0.02 estimated cost per six-case provider run. These are
  strict acceptance checks on a tiny dataset, not production quality percentages.
  Expected-fact substring checks do not establish semantic support for every sentence.
- Fresh environment: created empty `tmp/r7-fresh-env` with the R1 project-local
  Python 3.12.16/uv, explicitly directed Poetry 2.2.1 to that environment and installed
  all 167 locked distributions plus the project. `verify_environment.py` and pip check
  passed. The normal `.venv`, user data and credentials were preserved. Runtime,
  dependencies, caches and temporary files stayed on D:. The verification environment
  is retained; it consumes extra D: storage.
- Using that fresh interpreter, `verify_startup.py --live --groq` passed API and GUI
  startup, real cached embeddings/Chroma, upload/duplicate/replacement/restart/delete,
  authenticated mock routes, live Gemini and Groq cited answers with identical evidence,
  side-by-side GUI comparison, retrieved-document injection and unsupported-question
  abstention. Child processes and fixture data were removed. Credentials were not logged.
- Added `scripts/verify_core.py` as the mandatory offline gate, and documented offline,
  live and repeat clean-install procedures in README. `Verify-CleanInstall.ps1` exposes
  the independently executed clean-environment procedure for future reruns.
- Remaining Orange work: HTTPS/deployment, expiry-based document cleanup and disk
  quotas, distributed abuse controls, wider evaluation and load tests, real-browser
  acceptance, frontend polish and operational monitoring. Anonymous browser refresh
  intentionally starts a new workspace. No public deployment has been performed.

### R7 final gate and handoff

- `python -B scripts/verify_core.py` completed successfully: environment/lock checks,
  pip consistency, all **71 regression tests in 118.914 seconds**, and all six offline
  retrieval cases passed. Anonymous isolation tests are mandatory in that command.
- New tests, helpers, dataset, reports and acceptance scripts are added to Git tracking.
  `git diff --check`, staged whitespace checks, clean-install PowerShell syntax and a
  scan confirming current API key values are absent from tracked contents passed.
- R7.1–R7.9 are complete for the agreed anonymous recruiter-demo scope. Red core
  acceptance is ready for Orange. This is not public deployment approval or a claim
  of production security, broad factual accuracy or repeated-provider reliability.
- All changes remain local and uncommitted. Fresh verification environment is retained
  at `tmp/r7-fresh-env`; generated API/GUI smoke processes and fixture stores were cleaned.

| Date | Update |
| --- | --- |
| 2026-12-12 | Completed R7 core-demo acceptance: 71 tests, versioned dataset and live reports for both providers, fresh Python 3.12 locked install and live HTTP/GUI comparison passed. Preserved initial Gemini failure and recorded Orange limitations. |
