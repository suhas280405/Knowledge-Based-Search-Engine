# Knowledge Search — static prototype

The static pages can also be deployed on Vercel using `prototype-2` as the
project root and no build command. `vercel.json` forwards the workspace API
paths to the Render service, preserving same-origin browser requests. The
backend must be healthy before workspace functions can work. API credentials
belong on the backend, never in the static frontend or Vercel configuration.
Proxy upload sizes, long requests, session isolation, and rate limiting must be
tested on the actual deployment before sharing it. The backend's session
creation limit uses the immediate client's IP, which may group visitors behind
the proxy; do not trust forwarded addresses without a verified proxy policy.

From the repository root on Windows, run `. .\scripts\Activate-Project.ps1` and then `python -B deploy.py`. Open `http://127.0.0.1:7860/` (or the port set by `PORT`). The interface and API share the same origin. Select **Enter your workspace** to open the Documents page. The landing page sample questions and citations are illustrative.

The Documents page lists files indexed in the current temporary workspace. Add PDF, DOCX, TXT or Markdown files, search and filter the library, and delete individual files after confirmation. Upload and indexing happen on the backend, and workspace expiry is controlled by the server. Sample documents, when available, belong to a separate shared collection.

Ask & explore sends questions to the backend using the selected personal or sample scope. Each question is searched independently, so a later question does not inherit context from earlier messages. Returned citation markers open their corresponding passages. Stopping the wait does not guarantee that server-side processing has stopped. The current thread, source passages and draft are stored in the current tab and restored after refresh or navigation while the workspace remains valid. Starting a new thread or workspace expiry clears the saved conversation. If a page changes while waiting for an answer, the restored turn offers a retry without automatically submitting another request. Browser storage limits can prevent a conversation from being saved, and the page will show a notice if that happens. The landing-page example remains illustrative.

The workspace creates an anonymous backend session and retains it in the current tab through navigation and refresh. The server determines when it expires. Once expired, starting a new workspace is an explicit action. The API serves the pages from the same origin. Google Fonts are used when available, with system font fallbacks. Motion follows the operating system's reduced-motion preference.

Ask & explore uses a viewport layout with an independently scrolling conversation and a persistent composer. Inline citations open a collapsible source panel. Retrieval details expand above each answer. The sidebar provides a jump back to the first question in the current thread.
