---
name: semantic-service
description: Work on the ChayanJobs semantic search service. Use for changes to search ranking, synonyms, Hindi or Hinglish matching, typo tolerance, related content, near-duplicate reports, content kinds, the index workflow, snapshots, API endpoints or deployment, and when search returns wrong, missing or slow results.
---

# ChayanJobs semantic service

Read `docs/design.md` first: it lists the rules, the layers and which file to open for each change.

## Improve a query

1. Reproduce it: `uv run chayan-semantic search <query>`.
2. Add it to `tests/fixtures/golden.tsv` (query, tab, pattern the first hit must match) and see it fail.
3. Fix the cause, cheapest first: a synonym in `modules/text.py`, then a weight in `modules/engine.py`.
4. Run `uv run pytest -m model`. Gibberish must still find nothing, and no other query may get worse.

Do not tune against a query that is already in the file without rerunning all of them.

## Add a kind of content

1. `Kind` in `modules/documents.py`.
2. A query and a path in `services/database.py`, with the filter that makes it public. Pages that exist only in the
   website's code go through its `/api/content/static` instead.
3. The table in `tests/fixtures/website_schema.sql` and a case in `tests/integration/test_database.py`.
4. The kind in `tests/contract/test_http_contract.py`.
5. In the website: `SEARCH_KINDS` in `src/lib/search-types.ts` and a loader in `src/lib/search-engine.ts`.

## Search looks wrong in production

| Symptom | Look at |
| --- | --- |
| Website uses its built-in search | `/healthz` of the service, then `SEMANTIC_SEARCH_URL` and `SEMANTIC_SEARCH_KEY` |
| New posts are missing | The last run of the workflow "Update search index" |
| 503 | No snapshot could be loaded: check the `index` release and `INDEX_GITHUB_REPO` |
| 401 | The key is not one of `API_KEYS` |
| Slow | Number of documents in `/healthz` against the limits in `docs/design.md` |

## Never

- Write to the website's database, or connect as a user that can.
- Index anything a visitor cannot see: this repository's releases are public.
- Change the model without raising `model_id`; old vectors must not be compared with new ones.
- Change a field in `tests/contract` without changing the website first.

## Before you finish

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest --cov-fail-under=95
```
