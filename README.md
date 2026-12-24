# TrendLens

**Live: [trendlens.adil9.tech](https://trendlens.adil9.tech)** · [Benchmark](backend/eval/BENCHMARK.md) · [Design](backend/Design.md)

Ask *"What's new in AI this week?"* and get a short answer where every source is a real, recent
article. TrendLens collects tech news from six outlets every hour, searches it, and lets Claude
write the answer with citations.

## Use it in Claude Code

```
/plugin marketplace add rmadil9/trendlens
/plugin install trendlens@trendlens
```

Then: `/trendlens:brief AI chips week`. No API key needed. Details: [plugin/README.md](plugin/README.md).

Any other MCP client can connect to `https://trendlens.adil9.tech/mcp` (Streamable HTTP):

| Tool | What it does |
|---|---|
| `search_news` | Finds passages by meaning and exact words, for the last day, week or month |
| `get_article` | Returns the opening of one article and its link |
| `list_sources` | Lists the outlets and how fresh their news is |

## How It Works

```mermaid
flowchart LR
    feeds[6 RSS feeds] -->|hourly| ingest[Clean and split] --> qdrant[(Qdrant)]
    user[Website] --> search[Hybrid search + rerank]
    qdrant --> search
    search --> guard[AWS Guardrail drops articles with hidden orders]
    guard --> claude[Claude Sonnet 5.6]
    claude -->|up to 2 more searches| search
    claude --> answer[Answer with sources]
    claude -.->|error or budget spent| gemini[Gemini] --> answer
    code[Claude Code] --> mcp[MCP server] --> search
```

1. **Collect.** Feeds are read every hour. Articles are cleaned, checked for duplicates, split
   into chunks and stored with two kinds of vectors: meaning (Gemini) and exact words (BM25).
2. **Search.** Both kinds of search run inside the time window the user picked. A reranker keeps
   the best five passages.
3. **Check.** Amazon Bedrock Guardrails scans the passages, and drops any that try to give the
   AI orders. It is optional, and if AWS fails the site answers without it.
4. **Answer.** Claude reads them, may search twice more, and answers with citations from the
   Claude API. It cannot change the time window.
5. **Stay up and on budget.** If Claude fails or the daily budget is spent, Gemini answers.

## Benchmark

25 questions on 1,879 frozen articles, including questions with no answer and articles with hidden
instructions. An answer passes only if every check passes.

| | Gemini 3.5 Flash-Lite | Claude Haiku 5.5 | Claude Sonnet 5.6 |
|---|---|---|---|
| First run | 20/25 | 18/25 | 25/25 |
| After fixes | 41/50 | 43/50 | not run again in full |

The evals found that Gemini obeyed an instruction hidden in an article, and that Haiku sometimes
typed fake citations. Both were fixed. The set is small, and Sonnet is also the judge: see
[the full results and limits](backend/eval/BENCHMARK.md).

## Repository Layout

```
backend/    FastAPI service, MCP server, ingestion, retrieval, generation, evals
plugin/     Claude Code plugin
frontend/   React (Vite) UI — query box, answer panel, citations
nginx/      Production web tier — TLS, static serving, /api proxy, rate limiting
deploy/     Production cron scripts and crontab
docs/       Learning journal and design notes
docker-compose.yml        Local dev — Qdrant only
docker-compose.prod.yml   Production — nginx, backend, qdrant, certbot
docker-compose.vps.yml    Production behind an existing proxy — see deploy/VPS.md
```

Each side has its own README with setup details:
[backend/readme.md](backend/readme.md) · [frontend/README.md](frontend/README.md).
The full engineering write-up — every decision, tradeoff, and known gap —
is in [backend/Design.md](backend/Design.md).

## Quick Start

**Prerequisites:** Docker, Python 3.11+, Node 18+, a Gemini API key
(embeddings and backup answers) and an Anthropic API key (answers; optional).

```bash
git clone https://github.com/rmadil9/trendlens.git
cd trendlens
cp backend/.env.example backend/.env
# add GEMINI_API_KEY and ANTHROPIC_API_KEY to backend/.env

# vector store
docker compose up qdrant -d

# backend
cd backend
pip install -r requirements.txt
python -m scripts.seed_feeds       # fetch articles
python -m src.ingestion.pipeline   # embed them into Qdrant
uvicorn src.api.main:app --reload

# frontend (separate terminal)
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 and ask a question. Vite proxies `/api` to the
backend on :8000, mirroring what nginx does in production — so the client
code carries no environment branch.

## Deployment

Live at [trendlens.adil9.tech](https://trendlens.adil9.tech) on a single
VPS. Only nginx publishes ports:

| Service | Role | Exposure |
|---|---|---|
| nginx | TLS, static files, `/api` proxy, rate limiting | 80/443 |
| backend | FastAPI + uvicorn | internal only |
| mcp | MCP server, separate so its load or crash cannot stop the site | internal only, `/mcp` through nginx |
| qdrant | vector store | internal network only |
| certbot | Let's Encrypt renewal loop | — |

```bash
cp .env.example .env               # set DOMAIN and CERTBOT_EMAIL
cp backend/.env.example backend/.env   # set GEMINI_API_KEY and ANTHROPIC_API_KEY; the AWS part is optional
docker compose -f docker-compose.prod.yml up -d --build

# one-time certificate (--entrypoint certbot bypasses the renewal loop)
docker compose -f docker-compose.prod.yml run --rm --entrypoint certbot certbot \
  certonly --webroot -w /var/www/certbot -d "$DOMAIN" \
  --email "$CERTBOT_EMAIL" --agree-tos --no-eff-email
docker compose -f docker-compose.prod.yml restart nginx

crontab deploy/crontab.example     # hourly ingest :00, embed :05
```

On a server where another reverse proxy already owns ports 80 and 443, use
`docker-compose.vps.yml` instead: no published ports and no certbot. Steps are
in [deploy/VPS.md](deploy/VPS.md).

The frontend is served from the same origin as the API, so there's no CORS
to configure and no `BASE_URL` env var. Design rationale — including the
network segmentation and three deployment bugs that passed every
validation check — is in [backend/Design.md](backend/Design.md#9-deployment).

## Tech Stack

| Layer | Choice | Why |
|---|---|---|
| Vector store | Qdrant (dense + BM25 sparse, RRF fusion) | Native metadata filtering plus hybrid search for named-entity precision |
| Reranking | Cross-encoder (`ms-marco-MiniLM-L-6-v2`) | Cleans up hybrid candidates before generation |
| Embedding | `gemini-embedding-2` (Google, 768 dimensions) | Free tier, isolated behind a swappable interface |
| Generation | `claude-sonnet-5-6`, backup `gemini-3.5-flash-lite` | Best benchmark score, built-in citations; the backup is free |
| Article check | Amazon Bedrock Guardrails | Blocks hidden orders before the model reads them |
| MCP | Official Python SDK, stdio and Streamable HTTP | Any MCP client can use the news index |
| Backend | FastAPI (Python) | Async, auto-docs, Python-native |
| Frontend | React + Vite | Fast dev loop, interactive UI |
| Metadata store | SQLite | Article dedup and ingestion tracking |

## Known Limits

- News only goes back 30 days, from six English-language outlets.
- The site has no login. Rate limits and a daily Claude budget bound the cost.
- The article check misses subtle orders: it caught the 3 planted in the benchmark, but only 1 of
  5 others. It does not cover the MCP server.
- The benchmark is small, and no person has checked the judge's verdicts yet.
- No backups, no uptime alerts, and deployment is manual.

## License

MIT
