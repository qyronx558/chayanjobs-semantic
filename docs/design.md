# How the search works

```text
website database ──(on publish + daily, GitHub)──► snapshot: posts + vectors ──► service, all in memory
       ▲                                                                                     │ ranked ids
       └────────────── website reads the posts by id ◄── website /api/search ◄───────────────┘
```

## Rules

- **The website database is the only source of truth.** The snapshot can always be rebuilt from it. The website
  reads every result from its database with the "approved" filter, so an unpublished post is never shown.
- **The website starts an index update** whenever public content changes. Updates never overlap, and changes made
  during one are covered by a single next one. A daily run catches everything else.
- **New posts do not wait for the next index.** The website adds posts published since `indexed_at` to the first
  page. It loads them at most once a minute per server.
- **Search never depends on this service.** After an error or 1.5 s without an answer the website uses its
  built-in search and does not ask again for 30 s.
- **Guides and tools come from the website over HTTP** (`services/site_pages.py`). While it is down, the ones in the
  current index are kept, so an outage never removes them.
- **A bad index is never served.** Snapshots carry a checksum, an empty database is refused, and a snapshot that
  cannot be loaded leaves the current one in place.

## Code layers

Each layer may only use the one below it. `tests/architecture/test_layers.py` fails when an import breaks this.

```text
api/       HTTP only: endpoints, API keys, JSON bodies, status codes
  │
services/  connects the API to the modules; owns the database, the stored index and the model files
  │
modules/   business rules only: text, matching, ranking, what to embed again
```

| To change | Open |
| --- | --- |
| An endpoint, its limits or its JSON | `api/routes.py`, `api/schemas.py` |
| Who may call the API | `api/auth.py` |
| Which posts are public, or how they are read from the database | `services/database.py` |
| Where the index is stored, or its file format | `services/snapshot_store.py`, `services/snapshot_file.py` |
| The steps of a search or an index update | `services/search_service.py`, `services/index_service.py` |
| Which guides and tools are read | `services/site_pages.py` |
| The report of near-duplicate pages | `modules/duplicates.py` |
| Ranking, synonyms, typo tolerance | `modules/engine.py`, `modules/text.py`, `modules/lexical.py` |

`cli.py` starts everything and `config.py` holds the settings. The API gets types such as `Kind` through the
service, never from a module.

## Ranking

1. **Keywords** (`modules/lexical.py`): BM25 with extra weight on titles. Hindi and Hinglish are spelled the same way as
   English (`modules/text.py`), typos are corrected and the last word may be unfinished.
2. **Meaning** (`services/embedder.py`): `multilingual-e5-small`, on CPU. It gives unrelated text a similarity of about
   0.8, so `modules/engine.py` uses the distance from the median post for that query, not the similarity itself.
3. **Timing and intent**: newer posts gain, closed posts lose, and words such as "bharti" favour job posts.

To improve a query, add it to `tests/fixtures/golden.tsv`, then change synonyms in `modules/text.py` or weights in
`modules/engine.py` until `uv run pytest -m model` passes. The search terms users type are in the `SearchQuery` table.

## Limits

| Measured on a laptop with 30,000 posts | |
| --- | --- |
| One search | 10 ms median, 12 ms at p99 |
| Load | about 370 searches per second |
| Snapshot size | 30 MB |
| Loading a snapshot | 7 s, while the old one keeps answering |
| Peak memory | 1.1 GB, more while a new snapshot replaces the old one |

Every search compares against every post. That grows with the number of posts: revisit it (with an approximate
vector index) when p95 passes 50 ms, at roughly 150,000 posts. Feed jobs are capped at the newest 20,000
(`MAX_FEED_JOBS`).
