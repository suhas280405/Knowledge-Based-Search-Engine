# Orange phase: recruiter demo readiness

Project: Knowledge-Based Search Engine (RAG)

Current backend status and test handoff (updated 2026-12-17):
[Backend progress tracker](D:/Knowledge-Based-Search-Engine/BACKEND_PROGRESS_TRACKER.md).
This records the 200-block results, exact artifact paths and remaining closeout
steps; it does not replace the broader Orange acceptance gates below.

2026-12-17 backend checkpoint: focused 200-block closeout is complete. Final-code
upload/QA callbacks passed with eight provider requests, and 141 tests plus six
offline fixtures passed. Frontend work can proceed; visual/browser and hosted
acceptance gates remain open. See the tracker for measured improvements and limits.

Created / last updated: 2026-12-12

Baseline: `7e0b14b` — Red restoration and acceptance committed and pushed.

## Goal

Ship a credible portfolio demo that recruiters can try in a few minutes without
login. Finish deployment essentials, make the existing features clear, then choose
one small standout addition. This is a resume project, not a commercial SaaS launch.

Start with FastAPI, Chroma, CPU embeddings and the maintained Gradio interface.
Prefer one application instance with local storage and bounded work. O1 currently
has a Hugging Face CPU Basic via PRO proposal, not a purchased plan or a deployed
service. **O1 is paused at the user's request** while local Orange work proceeds.
Docker is optional: native Python hosting is also a candidate when O1 resumes.
The host, budget and packaging approach remain unconfirmed.

## What belongs in Orange?

| Category | Purpose | Examples |
| --- | --- | --- |
| Required operational work | Make the working core suitable for a public demo | HTTPS, cleanup, storage/concurrency/spending limits, hosted startup |
| Required presentation work | Help recruiters understand and use the project | Clear frontend, sample documents, readable evidence, screenshots and README |
| Optional additions | Add visible value after the demo is reliable | Provider timing, answer export or a measured retrieval improvement |
| Deferred complexity | No current portfolio need | Accounts, billing, organizations, distributed workers and multiple replicas |

Red's 71 tests, fresh installation and small live evaluations are the baseline.
They do not prove production security, arbitrary-document accuracy or hosting capacity.

## Remaining gaps found in this review

- O1 added a candidate Dockerfile and single-process entry point. Windows is the
  verified runtime; Linux hosting must still be checked against the lockfile.
- Local PyTorch/embedding dependencies require measured memory, build size, model
  preparation and cold-start time. Do not assume a small hosting instance is sufficient.
- O2 now cleans expired registered visitor stores using independent lifecycle records.
  Unknown historical stores are preserved; they are not silently adopted for deletion.
- O2 adds document/chunk caps, storage watermarks, bounded work/queueing and persistent
  usage reservations. Physical hosted disk limits and provider-account settings still
  need pre-deployment verification; these application controls do not prove capacity.
- GUI refresh starts a new workspace. O2 adds explicit expiry/revocation recovery.
  GUI-to-API traffic deliberately shares a host creation limit; forwarded headers
  cannot bypass it. Real-browser acceptance remains O5.
- O3 replaces manual document IDs and evidence textboxes with named selection and
  linked, expandable sources. Desktop/mobile UI checks passed locally; broader
  browser, quality, load and hosted acceptance remain O5/O6.
- README's introduction still emphasizes Gemini and broadly describes secure personal
  knowledge bases. It should match Gemini/Groq and the limits of anonymous sessions.
- The six-case synthetic evaluation is small. An initial Gemini failure was retained;
  later checks passed, but repeated reliability and broader document quality remain open.

## Priorities and order

O1 is **Paused**. O2's **local implementation and acceptance are completed**;
O2.5 account settings are deferred to O6.1a and remain unchecked. O3 local frontend
acceptance is **Completed**. O4 implementation and offline acceptance are **Completed**;
its live cited-answer gate remains part of O5 acceptance. O5–O9 are **Not started**
as complete workstreams. Checked tasks require evidence;
candidate packaging alone does not satisfy the deployment gate.

| Order | ID | Workstream | Priority / type | Completion check |
| --- | --- | --- | --- | --- |
| 1 | O1 | Deployment architecture and packaging | Required / deployment | Target-runtime build/start works reproducibly with measured resource needs |
| 2 | O2 | Workspace lifecycle and demo limits | Required / operational core | Cleanup and storage, concurrency and usage limits are verified |
| 3 | O3 | Frontend clarity | Required / presentation | A visitor can upload, ask, inspect evidence, compare and delete without technical guidance |
| 4 | O4 | Ready-to-try sample experience | Required / recruiter experience | A visitor gets a cited answer without uploading a file |
| 5 | O5 | Browser and quality acceptance | Required / verification | Independent browser sessions stay separate and demo scenarios pass repeatedly |
| 6 | O6 | Hosted deployment and basic operations | Required / deployment | HTTPS demo works from another device under documented limits |
| 7 | O7 | Portfolio documentation and handoff | Required / presentation | README, screenshots/video and resume claims match the live app |
| After essentials | O8 | Small visible additions | Optional | Choose at most one or two and verify their value |
| Only if justified | O9 | Retrieval experiment or custom frontend | Optional / larger change | Measured or visible benefit justifies the extra work |

Current sequence: **O2 -> O3 -> O4 -> local O5 checks and local O7 documentation**.
Then resume **O1 -> remaining target-runtime O5 checks -> O6 -> final O7 handoff**.
Local cleanup/limits, frontend improvements, samples and local acceptance do not
depend on choosing or purchasing a host. Keep the one-instance CPU design and
existing entry point while making those changes. Hosted acceptance, final resource
limits and a live URL remain pending; local work does not close deployment gates.

## O1 — Deployment architecture and packaging

**Status: Paused (2026-12-12, user request).** Preserve the completed local work
and unchecked acceptance tasks below. No Docker/WSL installation, hosting setup,
purchase or publication is needed to continue O2–O4. The original Docker proposal
and measurements below are historical evidence, not a committed hosting choice.
When resuming, choose native Python hosting or Docker, then verify the actual
runtime rather than requiring Docker specifically.

- [ ] **O1.1** Measure memory, model-load/startup time and storage needs. Choose the
  host and budget using current provider limits/prices when this task starts.
- [x] **O1.2** Choose one deployment layout. Assess mounting Gradio with FastAPI versus
  running both behind a simple proxy; prefer one public HTTPS origin and one instance.
  Document API routing, session transport and the actual startup command.
- [ ] **O1.3** Add one reproducible build/start definition for that target. If Linux or
  containers are chosen, verify Python 3.12, locked dependencies and CPU operation there.
  Preserve the working Windows setup; avoid unrelated dependency upgrades.
- [ ] **O1.4** Prepare embeddings explicitly during build/setup and verify health/readiness
  with a cold start. Keep provider keys server-side and configure allowed origins.
- [x] **O1.5** Decide persistent storage versus a deliberate demo reset on restart.
  Keep sessions, vector data and catalogs consistent; document reset/backup behavior.

Gate: a fresh target-runtime build starts reproducibly with known resource needs,
working readiness and a clear storage policy. Run relevant Red checks on that runtime.

### O1 decisions and verification (2026-12-12)

**Hosting recommendation:** one Hugging Face Docker Space on CPU Basic (2 vCPU,
16 GB RAM, 50 GB ephemeral disk). Compute is listed as free, but current creation
documentation requires PRO for personal Gradio/Docker Spaces: **$9/month** before
tax, plus any Gemini/Groq usage. Do not describe this as a guaranteed $0 service.
Use only CPU Basic; no GPU, paid storage, database service or extra frontend host.
No subscription, paid resource or deployment was created in this work.

Sources checked on 2026-12-12:
[pricing](https://huggingface.co/pricing),
[subscription requirement](https://huggingface.co/docs/huggingface_hub/main/en/guides/manage-spaces),
[disk/sleep limitations](https://huggingface.co/docs/hub/spaces-overview),
[Docker port/secrets setup](https://huggingface.co/docs/hub/en/spaces-sdks-docker).
CPU Basic can sleep when idle; accept a wake-up delay for this portfolio demo.
The local cached-model measurements below are not a hosted wake-up SLA.
Render's [512 MB entry instances](https://render.com/docs/compute-plans) offer
little headroom for this local embedding stack. Avoid buying one before measuring
the complete Linux app; a VPS also adds unnecessary server administration here.
The $9 recommendation is a proposed hosting budget, not authorization to purchase.
Provider usage caps remain O2.5; hosting price is not the total demo spending cap.

**O1.2 — completed:** `deploy.py` mounts the maintained Gradio Blocks at `/` on the
existing FastAPI app, with API routes registered first (`/sessions`, `/documents/*`,
generation routes, `/health`, `/ready`, `/docs`). Start with `python -B deploy.py`;
bind `0.0.0.0:${PORT:-7860}`, exactly one Uvicorn worker, no reload. The host supplies
HTTPS and forwards to port 7860; a Space README will need `sdk: docker` and
`app_port: 7860` at deployment time (O6). No separate proxy or second public service.
GUI callbacks retain per-browser Gradio state and send bearer tokens to
`http://127.0.0.1:$PORT`; the API resolves ownership. Synchronous callbacks run
outside the event loop, allowing the same server to answer loopback API requests.
The old two-process Windows launcher remains available for local development.
Compared with two services plus a proxy, mounting avoids extra process supervision
and model copies. All GUI loopback callers still share one IP; O2.5 must address
limits before public release. Proxy headers are disabled until explicitly trusted.

**O1.3 — in progress:** candidate `Dockerfile` uses Python 3.12.16, Poetry 2.2.1,
the unchanged `poetry.lock`, CPU runtime settings and an unprivileged UID 1000.
`.dockerignore` allows only application/build inputs; local `.env`, caches, data,
virtual environments and Git history are excluded. No dependency upgrades made.
Important: the existing Linux lock includes NVIDIA/Triton dependencies for torch;
CPU execution does not make that installation CPU-only or small. Measure its Linux
image/build footprint before accepting this candidate; consider a separately
verified CPU-wheel lock only if that footprint is unsuitable. Do not silently
replace the locked torch wheel in a build and call it lockfile-equivalent.
An explicit `verification` build target now runs the offline core gate with Linux
environment checks and the mounted deployment probe; the default `production`
target excludes test fixtures. Neither target has been executed on Linux here.
`verify_environment.py --container` checks the Linux application venv, CPU/local
model settings, storage/cache/temp containment and platform-specific locked packages;
it permits the image's system Python outside `/app`. The Windows default still
requires the base runtime and all development caches inside the checkout on D:.

**O1.4 — in progress:** the Docker build runs `scripts/prepare_models.py` explicitly,
stores the embedding cache in the image, and runtime uses local files only.
`/health` is liveness; `/ready` verifies writable storage, initializes embeddings
and Chroma, and checks Gemini client configuration without a billable call.
It does not validate live provider credentials or Groq availability. Docker probes
`/ready` with a startup grace period. Store GOOGLE_API_KEY and GROQ_API_KEY only in
Space Secrets at runtime; never build arguments, README or browser configuration.
The container sets `CORS_ORIGINS=[]`: the browser uses the same origin and GUI-to-API
traffic is server-side HTTP. Local Windows CORS settings are preserved.

**O1.5 — completed (policy):** choose ephemeral storage with **no persistence
guarantee**. Keep sessions, visitor vector stores, catalogs and the default index
together under `/app/runtime/data`; Gradio staging files use `/app/runtime/gradio`.
Do not mount a paid volume or set DATA_DIR outside that storage tree. A process
restart inside the same container may retain files; container replacement/rebuild
can reset the whole tree. Never promise every process restart erases uploads.
There are no visitor-data backups or restore workflow. Rebuild the future default
sample index from source (O4), never from visitor data. Browser refresh still starts
a new workspace. Time-based deletion, orphan cleanup and visitor-facing retention
copy remain O2; ephemeral disk does not implement those requirements.

**Verification commands:** activate the project environment, then run
`python -B scripts/measure_deployment.py` and `python -B scripts/verify_core.py`.
The measurement script starts a fresh real server with cached CPU embeddings,
temporary synthetic data and explicit mock generation, without paid calls. It
checks mounted UI/config/load callback, readiness, upload/list and cross-session
denial, then reports process peak RSS, timings and logical disk sizes. Memory is
for that small scenario, not concurrency capacity; model cache sizes can include
duplicate snapshot files. It does not overwrite the existing vector stores.

Latest local result (Windows 11, Python 3.12.16, 2026-12-12): health **47.22 s**;
first readiness initialization **3.32 s**, start-to-ready **50.53 s**; actual
Uvicorn process peak RSS **643.0 MiB**; cached gte-small files **64.6 MiB**;
installed Windows environment **1216.2 MiB**; one synthetic workspace plus empty
default store **0.52 MiB**. Mounted UI load callback (including session creation
over loopback), upload/list and cross-session 403 all passed. This was a fresh
process with an already downloaded model, alongside the regression run; timings
include local contention and do not measure network download or Linux cold start.
An earlier run measured 67.37 s and 643.3 MiB, illustrating local timing variation.
The approximately 643 MiB observed peak already exceeds a 512 MB instance, even before larger
uploads/concurrency; do not select Render Free/Starter for this unchanged stack.
These disk figures are not a Linux container image measurement or a global quota.

**Target-runtime blocker:** Docker is not installed/available on PATH here, and
the initial sandboxed `wsl --list --quiet` returned `Wsl/E_ACCESSDENIED`. A read-only
retry outside the sandbox succeeded but listed no installed Linux distributions.
No Linux build or target-runtime test has passed. O1.1, O1.3 and O1.4 remain
unchecked pending Linux resource/build/
cold-start evidence. O1's gate remains open; do not claim deployment readiness.
Next verification on a Docker-capable Linux runtime:
`docker build --target verification -t rag-demo-check .`, then
`docker build --target production -t rag-demo .`. Measure image size/build time,
run on CPU with a 2-vCPU/16-GB limit and explicit mock generation first, and check
`/health`, `/ready`, GUI callbacks and memory. README contains the commands.
After that, use runtime secrets for separate live acceptance. The Linux environment
check and verification target are prepared, but are not passing evidence until run.

## O2 — Cleanup, resource limits and session recovery

- [x] **O2.1** Choose an anonymous-data retention period and retain workspace lifecycle
  metadata independently of expired/deleted session records.
- [x] **O2.2** Add a small scheduled or startup cleanup procedure. Verify containment,
  retry and active-request coordination; delete only expired visitor data, including
  vectors/catalogs/temp files. Preserve the default sample index and legacy stores.
- [x] **O2.3** Bound total documents/chunks or bytes per workspace and global disk use.
  Reject excess work clearly before storage grows beyond the limit.
- [x] **O2.4** Bound concurrent ingestion and generation; use a short bounded wait or
  clear busy response. Avoid unlimited queued work on the single instance.
- [ ] **O2.5** Set application usage caps and provider-account spending controls where
  available. Account for two comparison calls and optional expansion. Check repeated
  session creation and shared GUI/proxy IP behavior; trust only known proxy headers.
- [x] **O2.6** Explain refresh/retention before upload. On expiry or revocation, offer a
  clear way to start a new workspace without suggesting old documents were recovered.

Gate: demonstrate cleanup, quota rejection, busy handling and expiry recovery with
synthetic data, no cross-session access, and no deletion of the sample index.

### O2 implementation and acceptance (2026-12-12)

**Retention:** keep the existing 24-hour session lifetime. New sessions also create
durable `workspaces` rows in `sessions.sqlite3`; pruning/revoking token rows cannot
lose those cleanup records. Revocation queues the old workspace for deletion.
Previously unregistered stores, including UUID-named directories, are preserved;
there is no attempt to infer their ownership from filenames. This deliberately
does not clean unknown historical data automatically.

**Cleanup:** the API sweeps at startup and every 300 seconds. It removes only expired,
registered visitor vector/catalog and scoped ingestion-temp directories. Requests
pin their owner until the ASGI response finishes; active owners are deferred. Paths
are checked for containment, links/junctions and overlap with the default index
before recursive deletion. Chroma clients are stopped for that workspace on Windows.
Failed deletions retain their registry entry for retry. These controls require one
API process/worker; direct offline scripts must not mutate visitor stores while the
server runs. They do not promise deletion during downtime or a file-lock failure.

**GUI staging:** separate startup/periodic cache cleanup uses full elapsed seconds,
waits for GUI callbacks and retries locked files. It also finds old crash leftovers
in the dedicated project `tmp/.../gradio` or `runtime/.../gradio` cache and removes
empty cache directories. This avoids Gradio 5.49.1's built-in `timedelta.seconds`
age check, which cannot expire files at a 24-hour threshold. Dependencies remain
unchanged. Document storage is excluded from staging cleanup.

| Default | Value / behavior |
| --- | --- |
| Workspace documents / chunks | 10 documents / 2,000 total chunks; replacements exclude the previous generation |
| Workspace disk admission | 64 MiB watermark plus conservative allowance for incoming upload/index work |
| Global disk admission | 512 MiB across application storage and configured Gradio staging |
| API work | 12 admitted protected requests, at most 1 ingestion and 2 generation requests; readiness initialization serialized |
| GUI queue | At most 16 queued events, default 2 workers per event listener |
| Session creation | 30/minute per observed connection host, 100/day globally, at most 1,000 lifecycle records |
| Provider allowance | 40 reserved attempts/session/day and 400 globally/day; persistent SQLite counters, reset at 00:00 UTC |
| Generation request body | 64 KiB before JSON parsing |

Document/chunk caps are exact admission checks. Disk figures are **watermarks, not
filesystem quotas**: uploads and index estimates are checked before embedding under
a storage-mutation lock, but bounded in-flight buffers, database/index allocation
and Gradio's upload endpoint can exceed the watermark. Subsequent ingestion is
rejected. Chroma may retain allocated space after individual document deletion;
expiry cleanup of the workspace directory releases it. Model/env caches are excluded.
Hosted disk enforcement and load sizing remain O1/O5/O6.

**Usage:** a generation request reserves its worst-case configured answer attempts,
including retries and one optional expansion. Comparison makes two API requests and
reserves each independently. Standalone expansion reserves one attempt; hypothetical
generation includes configured retries. Unused reservations (including abstention,
invalid requests or failures) are not refunded. Explicit mock calls do not consume
provider allowance. These counters are conservative application controls, not actual
token usage, successful-answer counts or dollar caps. Busy work is rejected with
429 before request-body buffering; upload/generation bodies are bounded. Forwarded
IP headers are ignored. GUI callers deliberately share the loopback creation limit;
there is no bypass that treats a user-supplied header as a trusted visitor identity.

**Recovery:** the UI explains refresh, retention, provider sharing and upload limits.
Expired access asks the visitor to click **Start new workspace**. That action creates
a new owner, revokes the previous token where possible, clears file selectors and
previous answers/evidence, and never replays an old upload/question. It does not
recover old documents. Access remains anonymous; no password/JWT/login was added.

**O2.5 account handoff:** application controls are implemented and tested. Actual
provider-account spend settings have **not** been inspected or changed; defer that
operator check to **O6.1a** with deployment. Official documentation checked on
2026-12-12 supports Gemini project caps in AI Studio's Spend page (appropriate
project role required, roughly 10-minute enforcement latency), and Groq monthly
organization limits under Settings -> Billing -> Limits (paid tier/owner required,
10–15-minute tracking delay). Neither is an instantaneous exact spending guarantee.
Do not activate paid billing merely to complete this checklist. Sources:
[Gemini spend caps](https://aistudio.google.com/docs/billing#project-spend-caps),
[Groq spend limits](https://console.groq.com/docs/spend-limits).

**Verification completed:** `python -B scripts/verify_core.py` passed environment
containment/lock checks, `pip check`, **89 tests in 129.258 seconds** (71 Red + 18
O2), and all six offline retrieval fixtures. O2 checks exercise real SQLite/Chroma
cleanup, preserved default/unknown stores, path/link/overlap refusal, active-owner
deferral, file-error retry, startup/periodic sweeps, quota and failed-replacement
behavior, busy/cancellation release, no body read on rejected ingestion, persistent
global/owner budgets, rollback, UTC reset, spoofed-forwarding rejection and deliberate
UI reset. Older API tests now use temporary application storage instead of visitor
data, so repeated regression runs do not consume the real demo's quotas.

`python -B scripts/measure_deployment.py` passed mounted API/UI load/session callback,
readiness, real CPU embedding upload/list and cross-session denial. Observed peak
RSS was 643.7 MiB; cached-model start-to-ready 66.63 seconds under local contention.
These numbers do not resume or close O1. `python -B scripts/verify_startup.py` also
passed the separate-process Windows API/GUI workflow, document replacement/restart/
deletion and mock generation. A real Gradio application lifespan check removed a
synthetic two-day-old crash leftover and its empty hash directory while serving the
UI. All child processes and synthetic fixtures were removed.

`git diff --check` passed. No paid provider calls, dependency changes, account/billing
changes, deployment or Git push. The O2 **local gate passed**; O2.5's external account
verification is still open at O6.1a. Next implementation step: O3.

## O3 — Improve the maintained frontend

- [x] **O3.1** Present a simple flow: try a sample or upload -> ask -> inspect evidence.
  Improve Gradio layout, spacing, typography, contrast and mobile readability first.
- [x] **O3.2** Show processing/busy states, prevent accidental duplicate submissions,
  show upload limits beforehand and explain extraction errors plainly.
- [x] **O3.3** Keep Gemini, Groq and Compare both prominent. Stack comparison panels on
  narrow screens and retain a successful answer if the other provider fails.
- [x] **O3.4** Show expandable evidence with filename, page/section and passage. Make
  citation-to-evidence navigation useful while safely rendering output.
- [x] **O3.5** Select documents by readable names with IDs behind the control; remove
  manual ID copying. Retain deliberate clear-all confirmation and useful empty states.
- [x] **O3.6** Explain the three search modes and show insufficient evidence, timeouts,
  limits and expired sessions in visitor-friendly language. Check keyboard navigation.

Gate: a new visitor completes the existing workflow without internal IDs or backend
terminology. Evidence and errors remain understandable and safely rendered.

### O3 implementation and local acceptance (2026-12-12)

**Completed locally.** Kept Gradio and the existing API. The maintained interface
now presents one page: **1. Add your documents -> 2. Ask a question -> 3. Check the
sources**. Document management and privacy details are secondary accordions. The
upload-to-answer flow is available now; the upload-free sample experience is still
O4, and the UI does not pretend an unprepared built-in collection has sample data.

| Previous issue | Change |
| --- | --- |
| Separate tabs hid the main workflow | One responsive page, consistent spacing, system fonts and light/dark theme tokens |
| Upload instructions and busy/errors were unclear | Visible file/batch/workspace limits and refresh/privacy warning; processing feedback; bounded `trigger_mode=once` events; plain-language error categories |
| Management required copying IDs | Filename picker with distinct labels for repeated names; internal IDs stay in control values; clear-all still requires confirmation |
| Evidence was plain text disconnected from answers | Escaped expandable passages with filename, page/section when available and collection; validated citation links target/focus the matching source summary |
| Comparison and sources could be confusing | Two answer cards with separate provider source targets; stack on narrow screens; keep success when another provider fails; no automatic correctness ranking |
| Stale reset results and upload resources | Reset cancels queued UI events, invalidates prior session state/results, and clears selected files/questions; batch file handles close on transport errors |

Readability checks include visible focus outlines, labeled Gradio controls, native
keyboard-operable source summaries, reduced-motion CSS and escaped output. Primary
button text/background measured **5.47:1** in light mode and **14.16:1** for the
observed dark hover state. This is not a claim of a full WCAG/screen-reader audit.
User-facing answers and metadata are never inserted as executable markup; only
validated source labels receive generated fragment links.

**Verification:** the offline core gate passed **98 tests in 134.080 seconds** (89 existing + 9 O3)
and all six retrieval fixtures, plus environment/lock and pip checks. Tests cover
provider-specific links, hostile text, error redaction, duplicate filenames, safe
delete/clear prerequisites, closed batch handles and dropping obsolete callback
results. A UI-construction test runs in an active event loop to avoid Gradio's
fallback-loop warnings during fixture creation. Separate-process Windows API/GUI
startup, document lifecycle/restart and mock generation smoke also passed.

Headless **Edge with Playwright 1.66.0** checked a synthetic local fixture server
using real cached CPU embeddings/Chroma and clearly labeled mock answer providers:
upload -> double-click Ask (one queued submission) -> two cited answers -> citation
focus and Enter expansion -> 375px stacked comparison/no horizontal page overflow
-> Tab/Space radio selection -> one-provider failure preserving the other answer
-> filename selection -> unconfirmed clear preserving the document. A second
independent dark-mode workspace remained empty and abstained with no citations.
Reduced motion was enabled; no browser page errors were recorded. The fixture
harness is retained in ignored `tmp/o3-ui-probe/`; screenshots are retained below.
No live Gemini/Groq request, paid call or provider-quality claim was made here.
Fixture server/browser processes were closed by the harness; synthetic vector data
and staging directories were removed after verification. The small ignored harness
and screenshot copies remain for reference.

Preview artifacts (synthetic local **mock** answers):
[desktop](screenshots/o3-desktop.png), [mobile](screenshots/o3-mobile.png),
[dark mobile](screenshots/o3-dark-mobile.png).

Browser tooling and profiles were kept in the ignored D: project cache/temp tree;
the Python manifest/lockfile and API keys were unchanged. O1 remains paused. Broader
format/evaluation cases, browser isolation edge cases, load sizing and hosted/live
acceptance remain O5/O6. Next task: O4 ready-to-try samples.

## O4 — Let recruiters try it immediately

- [x] **O4.1** Include a small synthetic/public sample corpus with clear reuse permission;
  build the default index reproducibly and keep it separate from visitor uploads.
- [x] **O4.2** Offer suggested questions for a supported fact, a multi-document answer,
  a missing-answer example and a Gemini/Groq comparison.
- [x] **O4.3** Briefly explain anonymous data handling and sending retrieved passages to
  the selected provider. Encourage non-sensitive demo documents.
- [x] **O4.4** Provide a screenshot/video fallback for provider outages or cold starts.
  Label any simulated output; do not present it as a successful live answer.

Gate: a first-time visitor reaches a useful cited answer without signup or a file.

### O4 implementation and offline acceptance (2026-12-15)

Shipped two fictional CC0 1.0 Markdown documents under `examples/demo/`, with four
suggested questions and expected evidence recorded in that directory's README.
`scripts/prepare_demo_samples.py` prepares only those files through the existing
document lifecycle. Repeated preparation with unchanged content/settings keeps the
same document/vector identities. It does not clear unrelated default documents or
visitor data. The mounted `deploy.py` entry point prepares the corpus during API
startup before accepting traffic; failures stop startup. Standalone local launchers
use the explicit preparation command. Candidate Docker packaging includes sources,
the preparation CLI and the labeled preview; Linux build acceptance remains open.

The sample selector sits above the upload workflow. **Try a sample** checks
`/demo-samples`, selects built-in search, fills the question/provider and clears
previous answer/evidence. **Ask question** is a separate deliberate generation
action; choosing comparison selects both providers. Unprepared samples give a clear
unavailable message without changing the current question/mode/provider. Existing
privacy/retention copy remains visible. The fallback accordion includes an explicitly
illustrative source-backed answer and an earlier local screenshot labeled synthetic
mock output. README media is also available while a sleeping host cannot serve UI.

Public deployment should use fresh default storage containing only the shipped
corpus; unrelated historical default documents are deliberately preserved locally.
Changing embedding/chunk settings requires an explicit offline rebuild and renewed
evaluation, not automatic deletion. Sample status checks current content/settings
and ready catalog records; it is not a live-provider credential or quality probe.

Four new offline tests passed: repeat preparation and unrelated-default preservation,
startup seeding, visitor delete/clear/expiry protection, unavailable/failed setup,
and sample-selection routing without generation. The mounted real-process probe
passed sample preparation/availability, Gradio sample selection, real cached CPU
retrieval of the expected files for supported and two-document questions, plus the
existing readiness/upload/list/isolation checks. Observed start-to-ready **55.16 s**,
peak server RSS **664.0 MiB**, synthetic storage **0.75 MiB** on Windows under local
contention. These are small offline scenario measurements, not hosted capacity.

The mandatory offline core gate passed **102 tests in 137.346 seconds**, all six
retrieval fixtures, environment/lock validation and `pip check`. `git diff --check`
passed. The fixed public fallback image is embedded in the UI rather than retained
in visitor staging, so retention cleanup cannot remove it from a running app.
After that preview adjustment, all nine frontend tests passed again, including
an assertion that the fallback is embedded in the constructed UI.

No live answer-provider calls were made. Live cited answers, missing-evidence
abstention with real providers, actual browser sample-flow acceptance and hosted
behavior remain O5/O6. The full O4 live gate remains open until those checks pass;
the sample implementation and local offline checks are complete. O1 stays paused.

## O5 — Browser acceptance and realistic quality checks

**In progress — resume investigation, 2026-12-15.** A user-supplied PDF was
inspected in disposable storage, without committing the document or extracted
personal text. Extraction found 3,049 characters on one page; ingestion created
four finite, normalized 384-dimensional vectors. Named-person queries strongly
matched the opening chunk, while the certification passage scored 0.4116 and
the second-internship passage 0.4253, outside the 0.4 cutoff. Strict selection
kept only the opening chunk for both questions. The new bounded PDF page-context
policy retains other candidates from the same anchored page/document/owner/store,
preserving top-k/context bounds and the global cutoff for other pages/documents.
It selected all four chunks for these questions without requiring re-ingestion.

Added retrieval stage/count diagnostics to both answer routes, visitor guidance
for empty/filter/provider-abstention outcomes, and an offline inspection CLI.
Regression tests cover the named-resume failure, document/page/owner/store
boundaries, empty/filtered abstention, context bounds and default-model initialization
without Unicode console output. The latter avoids a first combined/default request
failing on a Windows console that cannot encode the old checkmark print.

The mandatory offline gate passed 106 tests in 138.533 seconds and all six existing
retrieval fixtures, plus environment/lock/pip checks. After the console adjustment,
the five targeted page-context/initialization tests also passed. Existing synthetic
fixture accuracy remains small-scope evidence, not general resume accuracy.

Live callback attempts did not establish provider success: two Gemini requests
timed out, followed by busy responses while generation slots remained occupied.
Those failures remain open evidence; connectivity/provider timeout handling needs
further acceptance. A separate explicitly mocked provider checks whether required
resume facts reach generation through real upload/CPU embeddings/Chroma and GUI
callbacks, without treating fixture output as successful live Gemini/Groq answers.
The final isolated rehearsal passed all 12 assertions: two questions, both provider
selections and three modes. Personal/combined supplied required resume facts to the
test provider with linked citations; built-in correctly abstained. This exercised
Gradio client callbacks, not a manual browser session. Synthetic vector/staging
stores and child servers were removed; personal diagnostic reports remain only in
ignored `tmp/`. No resume file or extracted content was added to tracked fixtures.
Manual browser and live hosted acceptance remain open. O1 remains paused.

**Follow-up live investigation (2026-12-15):** previous sandbox connection timeouts
were not evidence of provider failure; the actual host app was reachable outside
the sandbox. After explicit approval for sending resume passages to Gemini/Groq,
the live host API returned cited resume answers for both Gemini questions and a
Groq certification answer; another Groq request failed citation validation. Real
Gradio callbacks returned cited Groq answers for both questions. Citation validation
remains enforced; occasional malformed provider answers are not silently accepted.

Inspection of the user's actual Chrome window revealed the continuing symptom:
the PDF was visible in the picker, but the current workspace showed **No documents
yet** and retrieval reported **no indexed passages**. Clicking **Add documents**
changed the catalog to **Ready to search — 4 passages**. Asking the same question
then produced a live Groq answer listing all three certifications with source S2
in that browser. Whether the empty state came from selection without indexing or
a refresh cannot be determined from that screen; both now get actionable guidance.

Added explicit selection-versus-indexing instructions and a personal-mode UI
preflight that checks the current catalog. Empty/failed/zero-chunk workspaces now
show **Add documents first**, without invoking generation or presenting the result
as an AI abstention. Catalog failures stay separate. Built-in/combined collection
semantics are preserved. Four regression tests cover this actual workflow issue.
The user's live browser was left showing its successful Groq answer; loading the
new preflight code requires the next application restart. Private diagnostic data
remains only under ignored `tmp/`; the resume is not added to Git.
Verification: 111 tests passed in 143.402 seconds. The mounted real-process probe
also passed the empty-workspace Ask preflight through Gradio's actual callback,
plus the existing sample/readiness/upload/isolation checks. Cached start-to-ready
was 53.04 seconds and peak RSS 664.8 MiB; these are local fixture measurements.

- [ ] **O5.1** Keep `python -B scripts/verify_core.py` mandatory. Add one modest CI
  workflow on the verified runtime when practical, without live keys or paid calls.
- [ ] **O5.2** Use two independent browser contexts: verify A's documents cannot be seen,
  cited, replaced or deleted by B. Cover refresh, expiry, comparison and clear-all.
- [ ] **O5.3** Extend evaluation to roughly 15–25 small cases across supported formats,
  multiple sources, missing evidence and a few injections. Repeat the key demo cases
  and retain failures to expose model variability.
- [ ] **O5.4** Measure a small expected concurrent visitor load, warm/cold latency,
  memory and cleanup behavior. Use the results to set limits; avoid scale claims.
- [ ] **O5.5** Repeat live acceptance after deployment/retrieval/prompt changes. Record
  deterministic tests, fixture fact checks and human answer review separately.

Gate: demo behavior, isolation and resource bounds pass on the target runtime.
Document weaknesses instead of adding unrelated features to obscure them.

## O6 — Hosted demo and basic operations

- [ ] **O6.1** Deploy the accepted build with HTTPS, server-side secrets, chosen storage
  and usage limits. Keep local development environments/caches on D:.
- [ ] **O6.1a** Complete the O2.5 provider-account handoff: inspect free/paid status and
  available account limits, configure an owner-selected budget where applicable,
  and record the actual setting/limitations before public access. No billing upgrade
  or spending-cap change is implied by local application acceptance.
- [ ] **O6.2** Verify from another device/network: no-login start, sample, upload, both
  answer providers, citations, deletion and readable failure behavior.
- [ ] **O6.3** Test restart/cold-start, persistence or reset, cleanup scheduling and health
  checks. Write a simple redeploy/rollback procedure.
- [ ] **O6.4** Keep minimal sanitized logs and a way to check health, disk use and provider
  consumption. Do not routinely log tokens, keys or private passages.

Gate: a shareable HTTPS link works within documented limits. Implementation and local
checks should be complete before any final publishing approval that is required.

## O7 — Portfolio presentation and release handoff

- [ ] **O7.1** Update the README opening, features and architecture to match the no-login
  Gemini/Groq demo; make the live URL and local startup easy to find.
- [ ] **O7.2** Replace outdated screenshots and record a short sample -> upload -> cited
  answer -> comparison walkthrough. Include a simple architecture diagram.
- [ ] **O7.3** Explain meaningful tradeoffs: anonymous isolation, abstention, citations,
  provider errors, retention and single-instance hosting. Link evaluation evidence.
- [ ] **O7.4** Write a few defensible resume bullets with verified measurements. Do not
  describe small synthetic fixture results as universal accuracy percentages.

Gate: the repository and hosted app tell the same credible story in a short review.

## Optional recruiter enhancements — choose after the essentials

| ID | Addition | Value | Scope limit |
| --- | --- | --- | --- |
| O8.1 | Answer time per provider | Makes the existing comparison informative | Show observed timing, not an automatic correctness ranking |
| O8.2 | Export an answer with sources | Useful take-away from the demo | Markdown/text download; avoid another rendering stack |
| O8.3 | Session-only question history | Improves a short demo | No accounts or cross-session persistence; disclose whether history affects answers |
| O9.1 | Hybrid retrieval or one reranker experiment | Demonstrates measured RAG work | Pick one, compare against baseline, retain only a useful improvement |
| O9.2 | Custom React frontend | More freedom for a polished UI | Optional replacement using the existing API; decide only if Gradio limits the desired presentation |

Gemini/Groq comparison, citations, abstention, expansion and three search modes already
exist. Demonstrate them well before adding more. Streaming, OCR, web ingestion and
external connectors can stay Green ideas unless the demo reveals a specific need.

## Explicit scope limits

No login/JWT/password system, billing, organizations, admin dashboard, Kubernetes,
Redis/Celery platform, multi-region deployment, multiple vector databases or broad
rewrite is required. Distributed rate limiting becomes relevant if multiple instances
are introduced; the first demo uses one instance, bounded work and spending controls.

## Tracking

Statuses: **Not started**, **In progress**, **Paused**, **Blocked**, **Completed**, **Reopened**.
Pick one workstream, reproduce the issue, implement it and record evidence before
checking its tasks. Keep live calls opt-in and preserve failed evaluations.

| Field | Current value |
| --- | --- |
| Next task | Continue O5 realistic document/provider acceptance, including live O4 sample gate; investigate provider timeout behavior |
| Active implementation | O5 in progress: resume retrieval regression fixed and diagnostics added; live/provider and browser acceptance remain open; O1 stays paused |
| Decision deferred with O1 | Choose host/budget and native Python versus Docker; actual target-runtime build/resource/cold-start acceptance remains required |
| Orange completion gate | O1–O7 verified: HTTPS demo, no login, isolated workspaces, usable UI and accurate portfolio documentation |
| Optional stopping point | Stop after O7; pursue O8/O9 only when the benefit warrants it |

## Verification and change log

| Date | Work | Evidence / result |
| --- | --- | --- |
| 2026-12-12 | Created portfolio-sized Orange plan | Reviewed Red handoff, runtime/configuration, sessions, maintained GUI, README and tracked deployment files. No Orange implementation or hosted acceptance performed. |
| 2026-12-12 | O1 started; O1.2 and O1.5 completed | Added `deploy.py`, candidate `Dockerfile`/`.dockerignore`, and `scripts/measure_deployment.py`. Verified one-process mounted GUI load/session callback, health/readiness, real CPU embedding upload/list and cross-session denial with temporary data and mock generation. Peak server RSS 643.3 MiB; cached-model start-to-ready 67.37 s on Windows. Recommended HF CPU Basic via $9/month PRO, ephemeral data and one instance; no purchase or publishing. |
| 2026-12-12 | O1 regression verification | `python -B scripts/verify_core.py` passed: Python/lock/environment checks, `pip check`, all 71 tests, and six offline retrieval cases. New Python entry points parse; `git diff --check` passed. No paid/live generation calls. Existing README and .gitignore edits preserved. Linux build/image sizing/cold start remain unverified: Docker unavailable and WSL has no installed distribution. O1 gate remains open. |
| 2026-12-12 | O1 repeatable target acceptance prepared | Added optional Docker `verification` target for the offline core gate and mounted smoke, plus a Linux-specific environment check without weakening Windows defaults. README includes build/run/resource-check commands. Python parsing, CLI help, Windows environment check and whitespace check passed after these additions; Linux-only branch/build remain unexecuted. Latest mounted probe: 50.53 s to ready, 643.0 MiB peak RSS, upload/list and cross-session denial passed. Repeated full offline gate passed 71 tests in 108.063 s plus all six retrieval fixtures. |
| 2026-12-12 | O1 paused; local Orange sequence updated | User deferred deployment. Preserved O1 code and incomplete gates, made Docker optional, and queued O2 lifecycle/limits/recovery before frontend and sample work. Local O5/O7 tasks can proceed; hosted acceptance and final live-demo documentation wait for O1/O6. Reviewed O2 sessions, ingestion and API/GUI ownership paths; no O2 code changes or completion claims in this planning update. |
| 2026-12-12 | O2 local implementation and acceptance completed | Added independent workspace retention records, startup/periodic safe cleanup, scoped ingestion staging, Gradio cache cleanup with elapsed-day handling, storage/document/chunk admission, bounded API work/UI queue, persistent daily provider reservations and explicit new-workspace recovery. Final offline gate: 89 tests in 129.258 s plus six retrieval fixtures; mounted and separate-process startup passed; real Gradio lifespan removed an expired synthetic cache file. No live provider calls or dependency upgrades. O2.5 account controls remain open at O6.1a; O1 stays paused. |
| 2026-12-12 | O3 frontend implementation and local acceptance completed | One-page upload/question/source workflow, filename picker, escaped linked/expandable evidence, responsive provider comparison, clearer limits/errors/progress and reset invalidation. Offline gate: 98 tests and six retrieval fixtures; API/GUI startup smoke passed. Headless Edge checked desktop/mobile/dark mode, upload, duplicate-submit prevention, citation focus/expansion, keyboard selection, partial failure, confirmation and an independent empty workspace. Saved labeled synthetic mock previews. No paid calls, Python dependency changes, deployment or Git push. |
| 2026-12-15 | O4 implementation and offline acceptance completed | Added two CC0 synthetic sample documents, idempotent preparation CLI and mounted startup seeding, sample availability check, four suggested questions, built-in/provider selection and clearly labeled illustrative/mock fallback. Four O4 tests added; mandatory offline gate passed 102 tests and six retrieval fixtures. Mounted sample selection and real CPU retrieval passed: 55.16 s start-to-ready, 664.0 MiB peak RSS. No live calls, dependency upgrades, deployment or Git push. O4 live/browser gate remains O5; O1 stays paused. |


### Provider reliability follow-up — 2026-12-15

Added provider pacing/cooldowns, explicit daily-quota and provider errors, bounded
citation regeneration, and an evidence audit. DOCX paragraphs are now grouped by
section (tables retain metadata); reindex existing DOCX files to apply this change.
Final Gemini 10-block acceptance: 60/60 HTTP successes, 59/60 reference-correct,
one false refusal (Q022 break-glass paraphrase), zero unsupported conclusions
observed, all five unanswerable cases handled correctly. Mandatory offline gate:
120 tests and six retrieval fixtures passed. Groq is explicitly pending at user
request: provider confirmed 100/day, zero remaining, 24-hour reset. The full audited
Groq set needs separate quota periods or a higher allowance. Larger documents have
not been run. Evidence: testing_data/stress_corpus/results/20261215T112657Z/SUMMARY.md.
