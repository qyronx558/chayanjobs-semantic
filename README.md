# ChayanJobs semantic search

Ranks everything on ChayanJobs (jobs, results, admit cards, answer keys, syllabi, admissions, notifications, private
jobs, companies, blog posts, guides and tools) by keywords **and** meaning, in English, Hindi and Hinglish, with typo tolerance.
The website asks it "which posts match?", gets ids back, and reads the posts from its own database.
It also answers "what is related to this page?" (`/v1/related/{kind}/{id}?among=guide`).

## Run it on your computer

Needs [uv](https://docs.astral.sh/uv/) and the website's local database.

1. Once: copy `.env.example` to `.env` and set `SOURCE_DATABASE_URL` to the website's `DATABASE_URL`.
2. Start it:

```bash
uv run chayan-semantic run
```

This reads the database, updates the index and answers on http://127.0.0.1:8100 (try it at `/docs`).
The first start downloads the language model once (about 135 MB). Later starts take a few seconds.

3. In the website's `.env` set `SEMANTIC_SEARCH_URL="http://127.0.0.1:8100"` and run `npm run dev` as usual.
   If this service is not running, the website uses its built-in search.

| Command | What it does |
| --- | --- |
| `uv run chayan-semantic run` | Update the index, then answer searches |
| `uv run chayan-semantic index` | Only update the index |
| `uv run chayan-semantic serve` | Only answer searches |
| `uv run chayan-semantic search railwy bharti` | Try one query in the terminal |
| `uv run chayan-semantic duplicates` | List pages that say nearly the same thing, to merge or hide from Google |
| `uv run pytest` | All tests, see [Tests](#tests) |

## Tests

`uv run pytest` runs everything. Add a folder to run one kind, for example `uv run pytest tests/unit`.

| Folder | What it checks |
| --- | --- |
| `tests/unit` | Each file on its own, in the same `api`, `modules` and `services` folders as the code |
| `tests/integration` | Parts together: HTTP, the SQL on a real PostgreSQL, the real model, searches during an update |
| `tests/e2e` | The real program: database to index to server to search |
| `tests/contract` | The endpoints and fields that the website depends on |
| `tests/property` | Rules that must hold for any text, tried with random input |
| `tests/quality` | Real queries find the right posts |
| `tests/performance` | A search stays fast with 10,000 posts |
| `tests/architecture` | The layers only import what they may |

The database tests start their own temporary PostgreSQL and never open the website's database. They need PostgreSQL
installed, or `TEST_DATABASE_URL` pointing to a server where they may create and drop a schema; otherwise they are
skipped. `uv run pytest -m "not model"` leaves out the tests that need the language model.

## Put it online

This repository is public, and so is the index in its releases. It holds only text already public on the website.

The index is built by GitHub Actions and stored as a release of this repository. The service only reads that
file, so it needs no database access and can be restarted or copied freely.

1. Push this repository to GitHub and add the secret `SOURCE_DATABASE_URL` (a **read-only** user of the
   production database). Run the workflow **Update search index** once; after that it runs daily and whenever the
   website publishes something (step 4).
2. Deploy the `Dockerfile` to any container host, close to the website's region, with 2 GB of memory:

   | Variable | Value |
   | --- | --- |
   | `API_KEYS` | A long random secret (`openssl rand -hex 32`). Comma separated, so keys can be rotated |
   | `INDEX_GITHUB_REPO` | `owner/name` of this repository |
   | `INDEX_GITHUB_TOKEN` | Only for a private repository: a token that can read its contents |

   Use `/healthz` as the health check.
3. In the website's hosting settings add `SEMANTIC_SEARCH_URL` and `SEMANTIC_SEARCH_KEY`, then redeploy.
4. To update the index on every publish, also add `SEMANTIC_INDEX_GITHUB_TOKEN` there: a fine-grained GitHub token
   for this repository only, with the permission **Actions: Read and write**.

To switch it off, remove `SEMANTIC_SEARCH_URL`. How it works: [docs/design.md](docs/design.md).
