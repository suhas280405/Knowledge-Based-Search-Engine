# Synthetic demo corpus, version 1

The two `sample-v1-*.md` documents were authored for this project. They contain
fictional people, policies, projects and dates, with no visitor or personal data.
These two documents are dedicated to the public domain under CC0 1.0:
https://creativecommons.org/publicdomain/zero/1.0/

Suggested checks:

| Question | Expected evidence |
| --- | --- |
| Who manages the Cedar project? | Cedar brief: Maya Rao |
| Who manages Cedar, and when does the Atlas support desk close on weekdays? | Cedar brief: Maya Rao; Atlas handbook: 17:00 UTC |
| What is Maya Rao's annual salary? | Not supplied; abstain without inventing a salary |
| When does Cedar launch? | Cedar brief: 14 March 2027; compare providers |

Prepare with `python -B scripts/prepare_demo_samples.py` in the activated project
environment, while the server is stopped. The mounted `deploy.py` entry point also
prepares samples at startup, before serving traffic. Cached local embeddings are
required; no answer-provider calls are made. A failed seed prevents that entry
point from starting rather than advertising an empty sample experience.

Preparation is idempotent for unchanged content and index settings. It adds only
these two files to the configured default collection; it never clears a collection
or copies visitor data. Existing unrelated default documents are preserved. Use
fresh default storage for the public demo so its built-in collection contains only
this corpus. Changed embedding/chunk settings require a deliberate offline rebuild
into fresh storage and renewed evaluation. Do not delete visitor storage to rebuild
samples. Replacements/rebuilds of ephemeral deployments seed again from these files.
