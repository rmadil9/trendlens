# TrendLens — Design Document

## 1. Problem Framing

**Problem statement:** Keeping up with tech/AI news means either reading raw
search-engine links with no synthesis, or asking a chat model that has a
training cutoff and no live grounding in what's actually happening this
week. TrendLens continuously ingests tech news from RSS, embeds it, and
answers natural-language questions with time-aware, multi-source, cited
synthesis instead of a link dump or a stale guess.

**Target user persona:** A technically curious reader (engineer, PM,
hobbyist) who wants a fast, source-backed pulse-check on a specific topic
("What's new with Anthropic?") without reading 5-10 articles themselves,
and who cares whether an answer is actually grounded, not just fluent.

**Success criteria:**
- Ingests from multiple reputable RSS sources on a schedule without manual
  intervention (see `scripts/cron/`)
- Answers are grounded only in retrieved chunks — verified by an eval, not
  just "it looks right" (see section 6)
- Time phrasing in the question measurably changes what's retrieved
  ("this week" vs. no time phrase produce different chunk sets)
- Every claim in an answer is traceable to a specific source + date
- Quality is demonstrable with real numbers, not just a demo that happens
  to work on the day someone watches it

**Out of scope, and why:**
- User auth / multi-tenancy — single-user portfolio demo, no access
  control need
- ~~Hybrid (dense+sparse) retrieval — dense-only is sufficient for tech-news
  vocabulary; deferred to section 11~~ — **this call was wrong.** The eval
  (query #7) showed dense-only had no mechanism to weight exact named-entity
  matches. Hybrid + reranking shipped 2026-07-13; see the Iteration log in
  section 6. Left struck through rather than deleted because the reasoning
  that produced the wrong call is the useful part.
- Paywalled / non-RSS sources — RSS is free, structured, and reliable
  enough; scraping paywalls adds fragility for little corpus value
- Real-time/streaming ingestion — hourly cron is good enough for a news
  digest use case; event-driven (RabbitMQ) is a deferred post-MVP upgrade
- Multi-turn conversation memory — every query is stateless; adding memory
  is scope creep for an MVP focused on single-shot grounded QA

## 2. Scope and MVP Definition

**MVP definition:** Ask a natural-language question about recent tech news
and get a synthesized, time-aware, source-cited answer grounded in an
auto-updating RSS corpus.

**Feature buckets:**

| Bucket | Features |
|---|---|
| MVP (built) | RSS ingestion (6 feeds), HTML cleaning + URL dedup, recursive chunking, OpenAI embeddings, Qdrant storage, time-filtered dense retrieval, GPT-4o-mini generation with citations, FastAPI backend, React frontend, cron-based auto-refresh (ingest + embed as two separate jobs), hand-scored eval harness |
| Post-MVP (deferred, reasoned about, not built) | RabbitMQ event-driven ingestion (listed in the decisions log as the eventual replacement for cron), hybrid/reranking retrieval, query rewriting, LLM-as-judge eval, scheduled digest emails, CI/CD, production Docker build |
| Skipped (not planned) | User auth, multi-tenancy, paywalled-source scraping, semantic response caching, streaming token-by-token responses |

**Build order** (matches `docs/learning.md` and commit history):
Day 1 — ingest + clean (RSS → SQLite) → Day 2 — chunk + embed + store
(SQLite → Qdrant) → Day 3 — retrieval + generation (the RAG core) →
Day 4 — FastAPI + React + cron automation → Day 5 — eval, one measured
iteration, polish.

## 3. Architecture

**Components:**

| Component | Responsibility |
|---|---|
| `ingestion/feeds.py` | Static list of RSS sources |
| `ingestion/fetcher.py` | Polls a feed, extracts or fetches full text, filters junk |
| `ingestion/cleaner.py` | HTML → plain text, strips paywalled/stub articles |
| `storage/article_store.py`, `schema.py`, `database.py` | SQLite persistence — dedup by URL, embed-queue tracking via `is_embedded` |
| `ingestion/chunker.py` | Splits article text into overlapping, word-bounded chunks |
| `ingestion/embedder.py` | Gemini embeddings over HTTP, batched, with retry |
| `storage/vector_store.py` | Qdrant collection lifecycle, idempotent upsert via deterministic point IDs |
| `ingestion/pipeline.py` | Orchestrates chunk → embed → upsert for unembedded rows |
| `retrieval/retriever.py` | Parses time phrase → filtered vector search |
| `retrieval/sources.py` | Dedupes chunks into a canonical source list (shared by API and CLI) |
| `retrieval/article_guard.py` | Drops chunks that carry orders for the AI, using Amazon Bedrock Guardrails |
| `generation/prompt.py` | Builds system/user prompt from chunks + question |
| `generation/answerer.py` | Decides who answers: Claude, or Gemini when Claude fails, has no key or is over budget |
| `generation/claude_generator.py` | Claude's tool loop (up to 2 extra searches) and its citations |
| `generation/generator.py` | Calls Gemini with retry and a fallback model |
| `storage/claude_spend.py` | What Claude and the article check have cost today, for the daily budget |
| `mcp_server/` | Read-only MCP tools over the news index, in their own container |
| `clock.py` | The current time, so evals can run on a fixed date |
| `api/main.py`, `routes/`, `models/`, `dependencies.py` | FastAPI HTTP layer, DI for the Qdrant client |
| `retrieval/reranker.py` | Cross-encoder rerank of the fused candidate set |
| `ingestion/sparse_embedder.py` | BM25 sparse vectors via fastembed, for the hybrid search's keyword leg |
| `frontend/` | React UI — query box, answer panel, citation list. Built into the nginx image; not a runtime service |
| `nginx/` | Production web tier — TLS, static serving, `/api` proxy, rate limiting, security headers |
| `deploy/cron/` | Production cron wrappers — `flock` on the host, work inside the backend container |
| `eval/` | Offline evaluation harness (separate from the running app) |

**Data flow — ingestion path:**
`run_ingest.sh` (cron, hourly at :00) → `seed_feeds.py` polls each RSS feed
→ fetch + clean → insert into SQLite with `is_embedded=0` (duplicates
silently skipped via the `url` UNIQUE constraint) → `run_embed.sh` (cron,
hourly at :05, a fixed 5-minute buffer after ingest) → `pipeline.py` pulls
all `is_embedded=0` rows → chunk → embed (Gemini) → upsert into Qdrant →
flip `is_embedded=1`.

**Data flow — query path:**
User question + selected time window (React UI or CLI) → nginx `/api/query`
→ `POST /query` → `cutoff_timestamp()` resolves the window to a Unix
cutoff → `embed_text()` (dense) and `embed_text_sparse()` (BM25) → two
Qdrant `Prefetch` legs, each filtered to that cutoff, fused server-side
with RRF → `rerank()` cuts the fused candidates to `RETRIEVAL_K=5` →
`article_guard` drops chunks with hidden orders →
`answer_question()` gives them to Claude, which may call `search_news` twice
more in the same window → citations become `[1]`, `[2]` → JSON
`{answer, sources, model}` → rendered in React. If Claude cannot answer,
`build_prompt()` → Gemini → `dedupe_sources()` gives the same JSON.

**Failure boundaries:**

| Failure | Handling |
|---|---|
| RSS feed down or malformed | Logged (`feedparser`'s `bozo` flag), that feed is skipped, other feeds continue |
| Article fetch fails, or text is too short (paywall/stub) or over 60,000 characters | Article silently dropped, never inserted |
| Duplicate URL | Silently skipped via SQLite UNIQUE constraint — `insert_article()` returns `False` |
| Chunk/embed fails for one article | Caught in `pipeline.py`; that article stays `is_embedded=0` and is retried on the next cron run, rest of the batch is unaffected |
| Chat completion transient failure (timeout, connection, 5xx) | `tenacity` retry, 3 attempts, exponential backoff, in `generator.py` |
| Claude is down, rate-limited, over budget, or gives no usable answer | `answerer.py` lets Gemini answer |
| AWS is down, slow (over 3 s) or refuses the article check | Logged, and the articles are used unchecked |
| Gemini's quota used up (429) | `generator.py` asks `LLM_FALLBACK_MODEL`; if it also refuses, the API returns 429 "Limit reached, try again later." |
| Embedding transient failure (timeout, connection, 5xx) | `tenacity` retry, 3 attempts, in `embedder.py` |
| Embedding quota used up (429) | `pipeline.py` stops the run and the queue waits for the next one; a query returns 429 |
| No chunks in the requested time window | `retrieve()` returns `[]`, `answer_question()` returns a canned "I don't know" message — no crash, no hallucination |
| Qdrant unreachable at API startup | `ensure_collection()` in the FastAPI `lifespan` raises — the app fails to start loudly rather than serving in a broken half-up state |
| Exception inside `/query` | Caught, logged with traceback, client gets a clean `500` JSON error instead of a raw traceback |

**Integration seams (swappable):**
- **Embedding model** — isolated behind `embed_text()`/`embed_chunks()`;
  the only other coupling point is the `DIMENSIONS` constant feeding
  Qdrant's collection config. Swapping to a local model touches 2 files.
- **LLM** — `CLAUDE_MODEL` picks the Claude model; `answerer.py` is the only
  place that chooses between Claude and Gemini.
- **Vector store** — `vector_store.py` is the only module that imports the
  `qdrant_client` SDK directly; `retriever.py` and `pipeline.py` never do.
- **Scheduling** — currently OS cron + `flock` shell scripts.
  `feeds.py`/`pipeline.py` have no knowledge of *how* they're invoked, so
  the planned RabbitMQ swap only touches the two shell entrypoints.

**Architecture diagram:** in the root `README.md`.

**Deferred components, and why:** RabbitMQ (cron is simpler and sufficient
at this volume — event-driven ingestion only pays off once feed volume or
latency requirements justify the operational overhead of a broker);
query rewriting (adds latency and another LLM call for a problem that a
better prompt or a rerank step might solve more cheaply first — and the
rerank step, added 2026-07-13, did solve it). Hybrid/sparse retrieval and
reranking were listed here as deferred until 2026-07-13 and are no longer.

## 4. Data Strategy

**Data sources:** 6 RSS feeds, chosen for reliability over coverage —
Ars Technica, TechCrunch, The Verge, Hacker News, MIT Technology Review,
Wired (`src/ingestion/feeds.py`). All are major outlets with stable,
long-lived RSS endpoints. Newsletter sources (mentioned as a possible
tier-2 source in earlier planning) were never added — RSS alone met the
corpus-freshness bar for the eval, so that tier was skipped rather than
built and unused. Hacker News RSS is a special case: it gives front-page
links, not full article text, so `fetcher.py` falls back to fetching and
cleaning the linked page for that feed.

**Ingestion pipeline (6-step flow):**
1. Poll a feed with `feedparser`; on a malformed feed, log a warning and
   continue rather than crash the whole run
2. For each entry, prefer inline full text from the feed (`content` or
   `summary` field) — cheaper and faster than a second HTTP request
3. If no usable inline text, fetch the article URL directly and clean the
   HTML (`cleaner.html_to_text` strips nav/header/footer/script/style tags)
4. Reject anything under 200 characters after cleaning — catches
   paywalled stubs and empty pages (`cleaner.is_too_short`). Reject anything
   over 60,000 characters too (`cleaner.is_too_long`): the free tier embeds
   30,000 tokens a minute, so a giant page can never pass and blocks every
   article behind it. This drops about 1% of articles, mostly long documents
   and shopping lists
5. Insert into SQLite; the `url` UNIQUE constraint does dedup for free —
   `insert_article()` just catches the `IntegrityError` and reports "skip"
6. New rows land with `is_embedded=0`, making them visible to the separate
   embed cron without ingestion ever touching Qdrant directly

**Chunking approach:** Recursive splitting via
`langchain_text_splitters.RecursiveCharacterTextSplitter`, 500-word chunks
with 50-word overlap, using a custom `length_function` that counts words
instead of characters (a cheap proxy for tokens without needing a real
tokenizer — see `docs/learning.md` Day 2 for the reasoning). Separator
priority is paragraph → line → sentence → word → character, so it only
falls back to a blunt cut when a single sentence exceeds the chunk size,
which is rare in news prose.

**Metadata schema** — SQLite `articles` table (see `src/storage/schema.py`): — SQLite `articles` table (see `src/storage/schema.py`):
  - `id` (PK, autoincrement)
  - `url` (`NOT NULL UNIQUE` — sole dedup anchor; no content-hash column)
  - `title`, `source`, `published_at` (ISO-8601 string), `raw_text`
  - `ingested_at` (defaults to insert time)
  - Indexes on `published_at` and `source` for retrieval-time filtering
  - Note: an earlier design used a `content_hash` (SHA-256) column as a
    second dedup anchor alongside `url`. It was removed — URL uniqueness
    alone was sufficient and the extra hash added no dedup value in
    practice.
- Dual storage architecture (Qdrant + SQLite): Qdrant holds chunk
  embeddings + payload for vector search; SQLite holds article-level
  metadata and is the source of truth for dedup (by `url`) and
  time-range filtering

**Data quality risks and mitigations:**
- *Paywalled/stub content* → `is_too_short()` rejects anything under 200
  chars post-cleaning; imperfect (a 250-char paywall teaser still gets
  through) but catches the obvious cases cheaply
- *Malformed RSS feeds* → `feedparser`'s `bozo` flag is checked and logged;
  the run continues instead of crashing on one bad feed
- *Boilerplate leaking into chunk text* (nav/share-buttons/newsletter
  signup text) → `cleaner.py` strips known non-content tags before
  extraction, but this is tag-based, not content-based — some navigation
  cruft still slipped into chunk previews during the eval run (visible in
  `eval/results/run_*.md`, e.g. "REGISTER NOW Most Popular..." prefixes on
  some TechCrunch chunks). Not corrected yet — a real, minor, observed gap.
- *Same story covered by multiple outlets* (e.g. the Sony PlayStation-disc
  story appeared near-identically across 5 sources in the eval corpus) →
  **not deduped** — `dedupe_sources()` only collapses by exact URL, so
  near-duplicate stories from different outlets both surface as distinct
  retrieved chunks and distinct citations. This is arguably fine (multiple
  independent sources corroborating a claim is a feature, not a bug) but
  it was never a deliberate design decision — worth stating explicitly
  rather than leaving it implicit.

**Retention policy:** Keep everything — no TTL or archival. Chosen because
storage is cheap at this volume and historical queries ("what happened in
AI last year") are a stated (if currently unsupported — see section 6,
query #10) product goal. Revisit if corpus growth becomes a real cost or
retrieval-latency concern (see section 11).

## 5. Retrieval and Generation

**Retrieval approach:** Hybrid. `retrieve()` issues two Qdrant `Prefetch`
legs — dense (cosine over `gemini-embedding-2`) and sparse (BM25 via
fastembed's `Qdrant/bm25`) — fused server-side with RRF
(`FusionQuery(fusion=Fusion.RRF)`), then reranks the fused candidates with
a local cross-encoder (`ms-marco-MiniLM-L-6-v2`) and cuts to
`RETRIEVAL_K`. `RETRIEVAL_CANDIDATES=20` controls how wide the fused
candidate pool is before reranking — deliberately wider than K so the
reranker has real material to choose between.

The reranker reads at most `RERANK_MAX_TOKENS=256` tokens of each question +
chunk pair, so a long chunk is scored on its opening only (the answer model
still receives the whole chunk). Chosen 2026-12-02 for speed: on the 4-vCPU
server, re-ranking 20 chunks took about 3.1 s at 512 tokens and 1.4 s at 256.
Over 8 questions, 256 kept 31 of the 40 chunks that 512 put in the top 5, and
the first-ranked chunk stayed in the top 5 every time. That measures agreement
with the old setting, not relevance.

*(This section described dense-only retrieval until 2026-08-17. Hybrid
search shipped 2026-07-13 — commit `f3f05ad`, see the Iteration log in
section 6 — and this section was not updated at the time. Noting the drift
rather than quietly overwriting it: a design doc that silently diverges
from the code is worse than one that admits when it did.)*

Still no similarity threshold — `retrieve()` returns the top-K reranked
chunks even when the best match is poor (deliberate for the eval's edge
cases, see query #11/#12 in section 6). The tradeoff is unchanged: an
unrelated top-5 still gets handed to the LLM, and the refusal guardrail is
the only thing between that and a hallucinated answer. What changed is how
often that situation arises, not what happens when it does.

**Embedding model:** `gemini-embedding-2` (Google API), requested at
`DIMENSIONS=768`. Questions and articles are marked with different text
prefixes (`embedder.py`), which this model uses in place of a task-type field.
The model and size are constants, not env vars, because changing either needs a
new Qdrant collection and a re-embed.

**Time-weighted retrieval mechanics:** The time window now arrives as an
explicit parameter from the UI's segmented control (`today` / `week` /
`month`), mapped to day counts by `WINDOW_DAYS` in `retriever.py`. This
replaced `parse_time_window()`, which sniffed time phrases out of the
question text. The reason for the change: keeping both meant a stray "this
week" inside a question could silently override the chip the user actually
selected — two sources of truth for one decision.

The cutoff is applied as a Qdrant `Range` filter **inside** each prefetch
leg, not as a post-filter in Python — this guarantees up to K results from
the correct window instead of risking 0 if the naive top-K-then-filter
order happened to be all-old.

*Consequence of the change worth stating:* the old "last year" gap
(query #10 in section 6) is no longer a silent parsing failure — it is now
simply unrepresentable, because the UI offers no such window. That is a
narrower product surface, not a fix. Queries about older news have no way
to ask for it at all.

**Prompt template:** Two-part system/user split (see `prompt.py`):
1. **System prompt** — role framing, "use ONLY the provided articles, no
   training-data knowledge," and the refusal instruction (revised
   2026-07-03 — see Iteration log below)
2. **User prompt** — each retrieved chunk tagged
   `[Article N | Source | Date | URL]` followed by its text, then the
   question, then formatting/citation instructions (cite inline as
   `[Source, Date]`, bold key entities, keep answers to 3-5 bullets or up
   to 2 short paragraphs)

**LLM choice:** `claude-sonnet-5-6` answers, because it scored best in
`eval/BENCHMARK.md`: 25/25, against 20/25 for Gemini and 18/25 for Haiku in the
first run. Gemini is the backup.

**Backup choice:** `gemini-3.5-flash-lite`, with `gemini-3.1-flash-lite` taking
over when its quota is used up. Chosen for the free tier after the OpenAI credit
ran out; `gemini-3.8-flash` was tried first but kept returning "high demand"
(503) and has a much smaller free allowance. Answer quality on this model has
not been evaluated.

**Hallucination guardrails:** (a) explicit "use ONLY the provided
articles" instruction, (b) an explicit refusal sentence the model must use
when nothing retrieved is relevant, (c) low temperature (0.2) to bias
toward the provided context over creative extrapolation, (d) citations
built from ground-truth retrieved-chunk metadata rather than parsed out of
the model's free-text output (`sources.py`) — so even if the model
mis-describes a source, the *source list itself* can't be wrong. Known
gap, found during this eval pass: the refusal instruction originally had
no notion of *partial* relevance, causing a dual-mode "partial answer +
refusal" bug — fixed, see Iteration log.

**Configuration parameters:** `RETRIEVAL_K=5`, `RETRIEVAL_CANDIDATES=20`,
`RERANK_MODEL`, `RERANK_MAX_TOKENS=256`, `TEMPERATURE=0.2`, `MAX_TOKENS=4096` (it also covers the model's hidden reasoning) — all
environment-overridable except temperature/max_tokens, which are hardcoded
constants in `generator.py` rather than env vars (inconsistent with the
others, minor). `MAX_QUESTION_LENGTH=1000` caps question length in
`api/models/request.py` (see section 7).

**What's deferred:** query rewriting — see section 3's "Deferred
components". Hybrid retrieval and reranking are no longer deferred; both
shipped 2026-07-13.

## 6. Evaluation

> **Reading note:** this section is a historical record of the July 2026 eval
> passes, kept as written at the time. It refers to `parse_time_window()` and
> to dense-only retrieval — both of which the code has since moved past (see
> sections 3 and 5). Those references are accurate descriptions of what was
> being evaluated then, not of the current system. The scores below have not
> been re-run against the current hybrid architecture; doing so is tracked in
> `STATE.md`.
>
> The current, automated evals are described in `eval/SCORING.md`, with results
> in `eval/BENCHMARK.md`. The old question files are in the git history.

**What's measured:** Precision@5 (of the 5 retrieved chunks, how many are
actually on-topic), time-filter correctness (does the retrieved date range
match what the query's time phrase implies), answer faithfulness (does
every claim in the generated answer trace back to a retrieved chunk), and
citation accuracy (does every inline `[Source, Date]` tag point at a chunk
that was actually retrieved and actually supports the claim it's attached
to). No LLM-as-judge or RAGAS — scored by hand against the rubric in
`eval/SCORING.md`. Deliberately black-box-free at this stage: hand-scoring
15 queries is fast enough not to need automation yet, and automating the
judge before trusting your own judgment on 15 examples just adds a second
thing that can be wrong.

**Test query set:** 15 queries across 5 categories (basic retrieval,
time-weighting, specificity, edge cases, answer synthesis) — see
`eval/test_queries.md` for the rationale behind each one and
`eval/queries.py` for the executable source of truth.

**Eval workflow:** `python -m eval.run_eval` (from `backend/`) runs all 15
queries through the live retrieve → generate pipeline and dumps chunks +
answers + citations to a timestamped file in `eval/results/`. Scoring is
manual against `eval/SCORING.md`'s rubric, recorded in
`eval/results/scoresheet.md`.

**Results** (run `run_20260703T125007Z.md`, post-iteration):

| Metric | Score |
|---|---|
| Retrieval Precision@5 (all 15) | 68% |
| Retrieval Precision@5 (excl. edge cases) | 82% |
| Time-filter Accuracy | 80% (12/15 — 3 expected fails, see below) |
| Answer Faithfulness | 87% (13/15) |
| Citation Accuracy | ~87% |

Time-filter "failures" are all in the edge-case bucket by design: #11-12
are fully off-topic queries with no time-relevant chunks to filter
correctly in the first place, and #10 is a *known, documented* gap —
`parse_time_window()` has no "last year" branch and silently falls back to
the 30-day default. That's a real product gap (queries about older news
silently return recent news instead of an empty/clarifying result) but not
a regression — it's flagged in the query set specifically to keep it
visible instead of letting it hide.

**What retrieval got wrong, and why it's more interesting than the
scores:**

- **Query #7** ("What did Anthropic say about Alibaba's Claude cloning
  attack?") scored 1/5 precision — narrow, named-entity queries pull in a
  lot of same-topic-wrong-story noise (an unrelated Europe heat wave
  article made the top 5 purely on "Anthropic" term overlap in a nearby
  newsletter blurb). The model still answered faithfully by leaning on the
  one good chunk, but mis-cited an unrelated chunk for a specific claim —
  a case where low retrieval precision leaked into citation accuracy.
- **Query #6 vs #4** — the query set originally asserted these should
  return *identical* chunks since `parse_time_window()` treats "recent"
  and "today" as the same 1-day window. They didn't, and that's correct
  behavior, not a bug: the time-window filter was identical in both runs,
  but `retrieve()` ranks by cosine similarity against the *literal query
  text*, and "What happened in AI today?" vs. "What's the recent AI news?"
  embed differently. Fixed the query set's documented expectation rather
  than the code — the code was right, the test's assumption wasn't.
- **Query #10** exposed a second-order failure on top of the known
  time-window bug: instead of noticing that its retrieved evidence was
  from *this week*, not *last year*, and qualifying the answer, GPT-4o-mini
  answered as if the mismatch didn't exist ("Last year, OpenAI was forced
  to update its models..." — describing a story from three days prior).
  The retrieval bug is documented and accepted for MVP; this generation-side
  compounding of it is a good candidate for a future guardrail (e.g. pass
  the resolved time window into the prompt so the model can flag a
  mismatch instead of silently absorbing it).

### Iteration log

**2026-11-28 — moved embeddings and generation from OpenAI to Gemini.** The
OpenAI credit ran out, so nothing could be embedded or answered. Embeddings are
now `gemini-embedding-2` at 768 dimensions in a new `trendlens_gemini`
collection (old collections left untouched); answers use `gemini-3.5-flash-lite`
with a `gemini-3.1-flash-lite` fallback. The pipeline embeds only the last 30
days, the widest window a query can ask for. The scores in this section were
measured on the OpenAI models and have not been re-run.

**2026-07-13 — added hybrid (dense+BM25) search and cross-encoder reranking
to fix query #7's documented precision failure.** The original eval (below)
flagged query #7 ("What did Anthropic say about Alibaba's Claude cloning
attack?") at 1/5 precision — dense-only search let an unrelated Europe
heat-wave article into the top-5 purely on embedding-similarity term overlap,
and the model went on to mis-cite an unrelated chunk for a specific claim.

Root cause: pure dense (cosine) retrieval has no mechanism to weight exact
named-entity/keyword matches — "Alibaba," "Claude," "cloning" all pull in
same-topic-different-story noise semantically close to the real answer.

Fix: `retrieve()` (`src/retrieval/retriever.py`) now runs dense + BM25
sparse search as two Qdrant `Prefetch` legs, fused server-side with RRF
(`FusionQuery(fusion=Fusion.RRF)`, requires Qdrant 1.10+ — bumped
`docker-compose.yml`/`qdrant-client` from 1.9.2/1.9.1 to 1.12.4/1.12.2), then
reranks the fused candidates with a local cross-encoder
(`cross-encoder/ms-marco-MiniLM-L-6-v2`, `src/retrieval/reranker.py`) before
cutting to the final `RETRIEVAL_K`. New sparse vectors are generated via
fastembed's `Qdrant/bm25` (`src/ingestion/sparse_embedder.py`); the existing
collection was backfilled into a new `trendlens_hybrid` collection
(`scripts/migrate_hybrid_schema.py`, blue-green — old `trendlens` collection
left untouched) since Qdrant can't add a named vector to an existing
collection in place.

Verified: re-ran query #7 post-fix — top result is now the exact
"Anthropic says Alibaba must be punished for largest Claude cloning attack"
article (rerank score 7.58, next-highest 2.79 — clear separation), #2 is the
directly-related TechCrunch follow-up, and the generated answer is fully
grounded with correct citations (no more mis-citation). Query #11 (NVIDIA,
never in corpus) still correctly refuses rather than hallucinating —
guardrail unaffected by the retrieval change.

**Caveat, not fixed here:** the eval harness's default `time_window="today"`
now returns zero chunks for all 15 queries regardless of retrieval quality —
the corpus's newest article (2026-07-05) is older than "today"'s 1-day
window relative to the current date. This is a corpus-staleness /
un-refreshed-cron issue, unrelated to this change, and predates it; the
verification above used `time_window="month"` to route around it. A full
rescored 15-query table against the original baseline methodology wasn't
produced, since doing so meaningfully requires fixing that staleness gap
first — otherwise the comparison wouldn't be apples-to-apples with the
2026-07-03 baseline run.

**2026-07-03 — partial-relevance answers were falsely triggering the
refusal guardrail.** Queries #3 and #15 (both multi-part questions where
only some retrieved chunks were on-topic) produced a real, well-cited
partial answer *followed by* the exact refusal sentence
("Sorry, I could not find relevant information...") tacked on at the end
— a dual-mode answer that undermines trust in the guardrail (if it fires
even when the model clearly did find something, users learn to ignore it).

Root cause: `prompt.py`'s system prompt told the model when to refuse
*entirely* but never said what to do when only *part* of a multi-part
question was answerable. The model applied the refusal literally to
whatever sub-question it couldn't source, even after already answering the
rest.

Fix: one change, in `src/generation/prompt.py` — added an explicit
instruction to answer the supported parts and silently omit the
unsupported parts, reserving the refusal sentence for when *none* of the
retrieved articles are relevant at all. No retrieval/chunking/K changes.

Before/after (`run_20260703T122508Z.md` → `run_20260703T125007Z.md`):
query #3 and #15 both lost the trailing refusal sentence while keeping
their existing citations unchanged; #9 additionally surfaced two claims
(Ford re-hiring engineers, a stratospheric-internet story) that were
present in the underlying chunk text all along but previously got
excluded by the same over-eager refusal framing. #11 and #12 (fully
off-topic queries) still refused cleanly — the guardrail still fires when
it should, it just no longer fires when it shouldn't. Diffed all 15
answers before/after: zero regressions, 2 clear fixes, 1 improvement as a
side effect.

## 7. Reliability, Security, and Cost

**Failure modes and mitigation:** see section 3's failure boundaries table
— the short version is: ingestion fails soft (skip and log), generation
fails soft (canned "I don't know" / retry-then-raise), the API fails loud
at startup if Qdrant is unreachable (fail-fast over serving broken), and
per-request errors return a clean 500 instead of leaking a traceback.

**Security considerations:**
- *API keys* — `GEMINI_API_KEY` and `ANTHROPIC_API_KEY` live in `backend/.env`, which is
  `.gitignore`'d (verified — never committed)
- *Prompt injection* — reduced, not solved. An article could contain orders for
  the model. Both prompts say that articles are quotes and that instructions in
  them must be ignored. Claude gets articles as `search_result` blocks, apart
  from the question, and its only tool is a read-only search. The evals plant
  such orders: Gemini obeyed 1 of 3 before its prompt said this, and 0 of 6
  after. Before a model reads them, Amazon Bedrock Guardrails also scans the
  articles (prompt attack filter, Classic tier, high threshold) and
  `article_guard.py` drops flagged ones. Measured on 2026-12-24: it caught the 3
  orders planted in the evals and 1 of 5 others, and flagged 0 of 106 normal
  passages. So it is an extra layer, not a wall, and a cleverer attack could
  still work. The MCP server does not use it.
- *AWS key* — may only call `bedrock:ApplyGuardrail` on one guardrail, and is
  blanked in the public MCP container.
- *Input validation* — `QueryRequest` rejects blank questions and caps
  length at `MAX_QUESTION_LENGTH=1000`; nginx independently caps the
  request body at 16k. The cap is a correctness fix as much as a quota one: an
  input over the embedding model's token limit would otherwise surface as an
  unhandled 500 rather than a clear rejection.
- *Rate limiting* — enforced at nginx via `limit_req`, two zones: 30r/s
  for static assets, 5r/m (burst 5) for `/api`. Deliberately at the edge
  rather than in the app: `/query` runs a synchronous CPU-bound
  cross-encoder rerank inside an async handler, so it blocks the event
  loop for its duration. Rejecting a flood before a Python worker is
  allocated protects availability, not just spend. The backend publishes
  no ports, so this cannot be bypassed by hitting `:8000` directly.
- *No authentication* on `/query` — still true, and an
  accepted risk now that the service is public. The rate limit bounds
  abuse; it does not prevent it. Anyone who finds the URL can spend the
  owner's model quota at 5 requests/minute per address.
- *CORS* — `ALLOWED_ORIGINS` env var, set to `https://trendlens.adil9.tech`
  in production, defaulting to `http://localhost:5173`.
  **Correction:** this section previously claimed CORS was locked to
  `localhost:5173`. It was not — `main.py` had `allow_origins=["*"]` until
  2026-08-17. Worth stating plainly because the doc asserted a control that
  did not exist.

  Also worth being precise about what CORS does: it is enforced by
  browsers, not servers. `"*"` never made the API reachable by anyone who
  couldn't already reach it with `curl`. What it did allow was any website
  building a frontend against this backend and funding its traffic with
  this project's API key. Direct scripted abuse is the rate limiter's
  job. The two controls are complementary, not redundant — and since the
  production deployment is same-origin (section 9), the browser never runs
  a CORS check at all. It is defence in depth against a future
  split-origin deployment failing open.
- *Security headers* — HSTS (1 year, no `preload`, no `includeSubDomains`),
  `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: strict-origin-when-cross-origin`, set at nginx. See
  section 9 for the inheritance bug that made these silently absent on the
  HTML document while present on the JSON API.
**Cost and quota:** Claude Sonnet costs about 2 cents a question. The article check
adds about 0.2 cents and 0.5 seconds per search, and shares the same budget.
`CLAUDE_DAILY_BUDGET_USD` (default 0.25) stops it after about 12 questions a day,
and Gemini answers until midnight UTC. Embeddings and Gemini answers use the free
tier, so their limit is requests and tokens, not money. Estimates for Gemini: one
question is about 4,000 generation tokens plus one small embedding request;
ingestion at `MAX_ARTICLES_PER_RUN=5` is at most about 120 embedding requests
and 275,000 tokens a day. The account's actual limits are shown in Google AI
Studio.

**Levers already in place:** `MAX_ARTICLES_PER_RUN` caps ingestion (the knob
for embedding quota), the 30-day embed cutoff, embedding batching
(`BATCH_SIZE=20`), the `is_embedded` flag preventing re-embedding, and
`RETRIEVAL_K=5` keeping prompts small.

## 8. Developer Experience

**Project structure rationale:** `src/` is split by pipeline stage
(`ingestion/`, `retrieval/`, `generation/`, `storage/`, `api/`), mirroring
the actual data flow rather than by technical layer — makes it obvious
where a change to "how chunking works" vs. "how the API responds" belongs.
`eval/` and `scripts/` sit outside `src/` deliberately: they're operator
tooling (run the pipeline once, ask a question from the CLI, score
quality) rather than part of the running application.

**Configuration strategy:** Environment variables via `.env` +
`os.getenv(..., default)` calls scattered at each point of use (e.g.
`RETRIEVAL_K` in `retriever.py`, `MAX_ARTICLES_PER_RUN` in
`seed_feeds.py`) rather than a single centralized settings object.
**Inconsistency worth knowing about:** `pydantic-settings` is a pinned
dependency in `requirements.txt` but is never actually imported or used
anywhere in `src/` — either a settings-object refactor was planned and not
done, or it's a leftover dependency. Not urgent, but worth either using it
or dropping it from `requirements.txt`.

**Abstraction decisions:**
- `src/storage/schema.py` holds DDL only, separate from `database.py`'s
  connection management — keeps schema changes and connection lifecycle
  independently testable/reviewable
- `retrieval/sources.py`'s `dedupe_sources()` is the single source of
  truth for "what counts as a cited source," consumed identically by both
  the API response (`query.py`) and the CLI (`scripts/ask.py`) — so the
  two can't silently disagree
- Citations are assembled from retrieved-chunk metadata, never parsed from
  the model's free-text output — parsing model output for structured data
  is fragile; ground-truth metadata isn't

**Logging approach:** Per-module `logging.getLogger(__name__)`, level
configured once per entrypoint (`INFO` for the API/pipeline/CLI scripts,
`WARNING` for the eval runner specifically so eval output stays about the
answers, not Qdrant/httpx request noise). No log aggregation or structured
logging (JSON logs) — plain text to stdout/files, redirected by the cron
scripts into `data/logs/`.

**Testing strategy:** 56 unit tests across 7 files, split from the original
single `test_day2.py` — article store (in-memory SQLite), cleaner, fetcher
(mocked HTTP), ingestion+storage (chunk boundaries, embedder payloads,
Qdrant ops), retrieval components (BM25 sparse logic, point construction,
cross-encoder sort order), retriever (time-window boundary arithmetic), and
source dedup. Tests needing live Qdrant/Gemini are marked
`@pytest.mark.integration` and excluded from CI, which runs
`pytest -m "not integration"`. See `tests/README.md`.

**Real gap:** still no coverage for generation (`prompt.py`,
`generator.py`) or the API routes — no FastAPI `TestClient` tests for
`/query` or `/health`. The eval harness (section 6) is the only thing
exercising the generation path, and it's a manual check.

**What the tests did not catch:** every one of the three deployment bugs in
section 9. Unit tests assert on functions; those failures lived in the
container image, the nginx config, and the interaction between them. That's
an argument for a smoke test against a running stack as a distinct layer,
not for more unit tests.

**Dependency management:** `requirements.txt` with pinned exact versions,
installed into a project-local `.venv`. No lockfile-based tool (Poetry,
uv, pip-tools) — pinned `==` versions in a flat file is simple and
sufficient at this project size.

## 9. Deployment

**Environment setup (local dev) — real, verified working:**
`docker compose up qdrant -d` for the vector store, `uvicorn
src.api.main:app --reload` for the backend, `npm run dev` for the Vite
frontend. This is the actual path exercised to run the eval in this
session.

**Production deployment — live at `https://trendlens.adil9.tech`** since
2026-08-17, on an 8GB/100GB VPS. `docker-compose.prod.yml` defines five
services; `docker-compose.yml` stays as the local-dev file, where Qdrant
publishes its ports so host-run `uvicorn` can reach it.

| Service | Role | Exposure |
|---|---|---|
| `nginx` | TLS, static files, `/api` proxy, rate limiting | **only** service publishing ports (80/443) |
| `backend` | FastAPI + uvicorn, single worker | internal networks only |
| `mcp` | MCP server, same image as the backend | internal networks only, `/mcp` through nginx |
| `qdrant` | vector store | `internal` network only |
| `certbot` | webroot renewal loop, 12h interval | shares cert volume with nginx |

**Same-origin, deliberately.** nginx serves the React bundle at `/` and
proxies `/api/*` to the backend on the same host and port. The alternative
— frontend on `trendlens.adil9.tech`, API on `api.trendlens.adil9.tech` —
was rejected because it makes CORS mandatory and load-bearing (misconfigure
it and the app breaks), adds a preflight round-trip per POST, and requires
a build-time `BASE_URL` env var and therefore one image per environment.
Same-origin deletes all three problems rather than managing them:
`client.js` calls the relative path `/api`, and Vite's dev server proxies
the same path so dev and prod behave identically. The cost is coupling the
frontend and backend to one domain — reversible later with a DNS record and
a CORS policy, so it is not a one-way door.

**The frontend is a build artifact, not a service.** There is no frontend
container. `nginx/Dockerfile` is a multi-stage build: stage 1 runs
`npm run build`, stage 2 copies `dist/` into the nginx image. The SPA does
no per-request computation — `npm run build` emits immutable files — so
running a process to serve them would add supervision, a health check, a
restart policy, and a network hop for no capability gained. (The intuition
that it *is* a service comes from `npm run dev`, which is a long-running
process — but that's a build tool doing hot-reload, and it must never run
in production. If this moved to Next.js with SSR, the frontend would
genuinely become a service and this decision would flip.)

**Network segmentation is structural, not conventional.** Two Docker
networks: `edge` (nginx ↔ backend ↔ certbot) and `internal`
(backend ↔ qdrant, declared `internal: true` so it has no route out).
Backend bridges them; nginx has no path to Qdrant at all. This matters
because Qdrant ships with no authentication — publishing 6333 on a public
VPS would put an open vector database on the internet. A compromised nginx
cannot reach it, not because a rule forbids it, but because no network path
exists.

**Model weights are baked at build time.** `reranker.py` and
`sparse_embedder.py` both lazily download from HuggingFace on first use.
Left to runtime that means a stall on the first query after every deploy
*and* a hard dependency on HuggingFace being reachable for the app to serve
at all. The builder stage downloads both, so it's a cost paid once. Backend
image is 2.37GB (torch dominates); nginx is 83.5MB.

**TLS.** Let's Encrypt via certbot's webroot plugin. The bootstrap deadlock
— nginx won't start without a certificate, certbot can't get one without
nginx serving `:80` — is resolved by `15-ensure-certificate.sh`, which
writes an include file pointing at a self-signed placeholder when no real
certificate exists, and at the real one when it does. Renewal is a 12h
`certbot renew` loop plus a 6h `nginx -s reload` (nginx only reads
certificates at start or reload; without the reload the site would serve an
expired cert ~90 days after deploy, long after anyone is watching).

**Three silent failures found during deployment.** All three passed
`nginx -t` and the unit tests. All three were caught only by asserting on
actual responses:

1. *The compose `command:` override disabled the nginx entrypoint.* The
   nginx image runs its `/docker-entrypoint.d/` scripts only when `$1` is
   literally `nginx`. Wrapping the command in a shell made `$1` `/bin/sh`,
   so envsubst never templated the config and the cert script never ran —
   silently, with no error. Fixed by moving the reload loop into
   `40-reload-loop.sh` and leaving `command` alone.
2. *Baked model weights were root-owned.* The builder runs as root, the
   runtime as uid 10001, so fastembed couldn't write its tree cache. It
   degraded rather than crashed — the weights still loaded — which is
   exactly why it would have gone unnoticed.
3. *`add_header` inheritance dropped every security header on the HTML
   page.* In nginx, a block that declares any `add_header` discards all
   inherited ones. `location /` set `Cache-Control`, silently dropping
   HSTS, `X-Frame-Options`, `X-Content-Type-Options`, and `Referrer-Policy`
   — while `/api/` (which sets no header) kept them. Headers were present
   on the JSON API and absent on the document: the exact inverse of what
   matters. Fixed by factoring them into
   `nginx/snippets/security-headers.conf` and re-including per location.

**CI/CD approach:** GitHub Actions (`.github/workflows/ci.yml`), two jobs —
backend unit tests (`pytest -m "not integration"`, with the cross-encoder
weights cached) and frontend lint + build. Integration tests requiring live
Qdrant/Gemini stay local-only. Deployment itself is still manual
(`git pull && docker compose -f docker-compose.prod.yml up -d --build`) —
no deploy-on-merge.

**Behind an existing proxy** (`docker-compose.vps.yml`, steps in
`deploy/VPS.md`): for a server where another app's Caddy owns ports 80/443.
nginx publishes nothing, serves plain HTTP on a shared network that only it
and the proxy join, and takes the visitor's address from `X-Forwarded-For`,
trusted from that network only — otherwise every visitor would share one rate
limit. The routes and limits are snippets shared with the TLS setup.

**Scheduling in production:** host crontab as the `adil` user, hourly ingest
at `:00` and embed at `:05`, via `deploy/cron/`. The scripts `docker compose
exec -T` into the running backend; `-T` matters because cron has no TTY and
`exec` fails outright without it. `flock` stays on the host rather than in
the container — the lock's job is to stop overlapping cron firings, so it
belongs on the same side as the thing it guards.

**Demo strategy:** the live site, and the Claude Code plugin in `plugin/`.

**Observability:** logging only — no metrics, tracing, or alerting.
`/health` now checks Qdrant *and* the specific collection, returning 503
when degraded (it previously returned a static `{"status": "ok"}` and could
report healthy through a total outage — a health check that cannot fail
carries no information). Checking the collection rather than just the
connection is deliberate: Qdrant being reachable is not the same as Qdrant
holding the collection this app queries.

**Known deployment gaps:** no deploy-on-merge; no log rotation on
`logs/*.log`; no backup of the Qdrant volume or SQLite DB; no uptime
monitoring, so a container that stops restarting would go unnoticed until
someone visited the site.

## 10. Decisions Log

A running table of every significant decision:

| Decision | Chosen | Alternatives Considered | Why |
|---|---|---|---|
| Vector store | Qdrant | pgvector, ChromaDB, FAISS | Native metadata filtering for time-weighting |
| Embedding | gemini-embedding-2 (API), 768 dims | OpenAI (previous), local model, Cohere | Free tier; nothing extra to run on the server |
| Answer model | claude-sonnet-5-6, Gemini as backup | claude-haiku-5-5, Gemini only | Best eval score; a daily budget caps the cost |
| Search control | One search by code, then Claude may search twice | Claude decides every search, or no extra search | Always grounded, and simple questions stay fast |
| Article check | Bedrock Guardrails; answer anyway if AWS fails | Refuse to answer when AWS fails; prompt instruction only | A second layer that cannot take the site down |
| MCP server | Its own container | Inside the backend, or local only | A crash or heavy load cannot stop the site; costs about 520 MB more memory |
| Eval data | Frozen private news copy | Made-up public articles, live news | Realistic and repeatable; others cannot rerun it |
| Backup LLM | gemini-3.5-flash-lite, fallback 3.1 Flash-Lite | gemini-3.8-flash, gpt-4o-mini (previous), Groq, Cohere | Free tier with a larger allowance than 3.8 Flash |
| Chunking | Recursive, 500 tokens | Fixed-size, semantic | Respects text structure, predictable size |
| Message broker | RabbitMQ | Redis Streams, Kafka | Reliable delivery, DLQ support, right-sized |
| Frontend | React | Vanilla HTML+HTMX, Streamlit | Polished UX for portfolio demo |
| Retrieval | Hybrid dense+BM25, RRF, cross-encoder rerank | Dense only | Dense alone let same-topic-wrong-story noise into top-5 on named-entity queries (eval query #7) |
| Data retention | Keep everything | TTL-based cleanup | Storage is cheap, enables historical queries |
| Time window | Explicit UI parameter | Parsing phrases from question text | Two sources of truth let a stray "this week" override the user's actual selection |
| Reverse proxy | nginx | Caddy | Caddy automates TLS in ~10 lines; nginx chosen deliberately for the learning value of owning certbot |
| Origin strategy | Same-origin (`/api` path) | Split-origin (`api.` subdomain) | Deletes CORS and the BASE_URL env var entirely rather than configuring them |
| Frontend packaging | Build artifact compiled into the nginx image | Its own container | SPA does no per-request work; a process to serve static files buys nothing |
| Containerization | All 4 services in Docker | nginx+certbot on host, app in Docker | Repo is the deployment; reproducible on any box |
| Rate limiting | nginx `limit_req` | App-level (slowapi) | Rejects before a worker is allocated; the rerank blocks the event loop |
| Network topology | Two networks, qdrant internal-only | One network | Qdrant has no auth — reachability should be structural, not conventional |
| Deployment | Manual → GitHub Actions | CI/CD from start | Ship MVP faster, automate once stable. CI shipped 2026-07-18; deploy still manual |

## 11. What I'd Do Differently at Scale

Done since this list was written: hybrid retrieval (2026-07-13), CI
(2026-07-18), rate limiting (2026-08-17).

- Qdrant clustering for availability
- Kubernetes for multi-node deployment
- Log aggregation (ELK or CloudWatch) — currently plain files with no rotation
- Automated eval in CI/CD pipeline
- LLM-as-judge for continuous quality monitoring
- Cost alerting and budget caps on the model provider — the largest remaining gap now
  that the API is public and unauthenticated
- User authentication
- Deploy-on-merge rather than manual `git pull` on the server
- Backups for the Qdrant volume and SQLite DB — neither is backed up today
- Uptime monitoring — nothing would notice if the stack stopped serving

## 12. What I Learned

> **Draft, not final** — this is meant to be personal reflection, and I
> (Claude) can only draft it from `docs/learning.md` plus this eval
> session, not from what actually surprised *you*. `docs/learning.md`
> has rich Day 1-3 entries but nothing logged for Day 4 (API + frontend +
> cron) or Day 5 (eval) — worth backfilling those before treating this
> section as done, since the best material here is usually the specific
> moment something clicked, and only you have that for Days 4-5.

**Key lessons:**
- Retrieval and generation are separate failure surfaces with separate
  fixes. A bad answer can come from the wrong chunks being retrieved
  *or* the right chunks being retrieved and misused — conflating the two
  wastes debugging time. The eval's per-query breakdown (query #7 vs.
  #3/#15) made this concrete: #7 was a retrieval problem, #3/#15 were a
  prompt problem, and they needed different fixes.
- Filters and rankings are different mechanisms and can disagree without
  either being "wrong." `parse_time_window()` correctly resolved "today"
  and "recent" to the same cutoff, but the two queries still returned
  different chunks — because ranking runs on the literal question
  embedding, not the normalized time phrase. The eval's own documented
  expectation (query #6 "should match #4") was based on not fully
  tracing through this distinction.
- A guardrail instruction needs to cover the partial case, not just the
  binary case. "Refuse if you don't know" sounds complete but silently
  assumes "know" is all-or-nothing — real multi-part questions aren't.
- Idempotency (deterministic Qdrant point IDs from `url + chunk_index`,
  the `is_embedded` flag as a work queue) makes cron-based retry safe by
  construction — a failed run doesn't need special recovery logic, it
  just re-runs.
- **Config that validates is not config that works.** The three
  deployment bugs in section 9 all passed `nginx -t` and the full unit
  suite. Each was a *semantic* failure — an entrypoint that skipped its
  init chain, a cache directory the runtime user couldn't write, a header
  set that got silently replaced instead of extended. The only thing that
  caught any of them was asserting on real responses from a running stack.
  Validation checks that a config is well-formed; it cannot check that it
  means what you intended.
- **Silent degradation is worse than a crash, and it's the default.** All
  three bugs failed in the quiet direction: nginx served *a* page, the
  reranker still loaded its weights, the API still returned its headers.
  A crash would have been found in seconds. Systems that fail soft need
  assertions precisely because they won't tell you.
- **Deleting a problem beats configuring it.** Same-origin deployment
  removed the CORS question and the `BASE_URL`-per-environment question
  outright, rather than answering each correctly. The cheapest bug is the
  one the architecture makes unrepresentable.

**What surprised me (per the Day 2-3 notes):** that embeddings are a
one-way transformation — the LLM never sees the vector, only the payload
text stored alongside it; that batching API calls is ~100x faster for
the same cost, because network round-trips dominate, not computation; and
that Qdrant's pre-filter-then-search order matters — filtering after
search risks silently returning 0 results if the top-K-by-similarity all
happen to be outside the time window.

**What I'd do differently next time:** write the eval query set *before*
finishing generation, not after — several of the assumptions baked into
`test_queries.md` (like query #6's "should match #4") turned out to
reflect a mental model of the system that wasn't quite right, and having
the eval exist earlier would have surfaced that during design instead of
during scoring.

**How this transfers:** the retrieval/generation failure-surface split,
the filter-vs-ranking distinction, and "guardrails need to handle partial
cases" are not specific to news RAG — they apply to any system that
retrieves context and then generates conditioned on it.
