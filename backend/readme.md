# TrendLens

A time-weighted RAG system that ingests tech news from multiple sources
and lets you ask questions like *"What's new in AI this week?"* — getting
synthesized, source-cited answers grounded in recent articles.

## Why This Exists

Keeping up with tech news is overwhelming. Google gives you individual
links. ChatGPT has a knowledge cutoff. Newsletter aggregators organize
but don't synthesize. TrendLens maintains a continuously updated
knowledge base of recent articles and lets you query it conversationally,
with time-awareness built into retrieval — recent content is prioritized,
not just similar content.

## How It Works

1. **Ingestion** — RSS feeds are polled on a schedule. Articles are
   fetched, cleaned, and deduplicated.
2. **Processing** — Articles are split into chunks with metadata
   (source, date, title) and embedded using Google's
   gemini-embedding-2 model.
3. **Storage** — Embeddings are stored in Qdrant (vector search).
   Article metadata lives in SQLite (deduplication, tracking).
4. **Retrieval** — User queries are embedded, then matched against
   chunks filtered by time window. "This week" only searches the
   last 7 days.
5. **Article check** (optional) — Amazon Bedrock Guardrails scans the retrieved
   chunks and drops any that try to give the AI orders.
6. **Generation** — Claude Sonnet 5.6 writes the answer from the retrieved
   chunks, with citations from the Claude API, and may search twice more.
   Gemini 3.5 Flash-Lite takes over if Claude fails or its daily budget is spent.

The MCP server in `src/mcp_server` offers the same search to other AI apps:
`python -m src.mcp_server` runs it on stdio, `--http` on port 9000.

## Architecture

See [Design.md](Design.md) for detailed design decisions,
tradeoffs, and engineering reasoning.

## Quick Start

### Prerequisites
- Docker and Docker Compose
- Gemini API key (embeddings and backup answers)
- Anthropic API key (answers; without it Gemini answers)
- Optional: an AWS key and a Bedrock guardrail (article check; without them articles are not checked)

### Run locally
```bash
git clone https://github.com/rmadil9/trendlens.git
cd trendlens
cp backend/.env.example backend/.env
# Add GEMINI_API_KEY and ANTHROPIC_API_KEY to backend/.env

# Start infrastructure
docker compose up qdrant -d

# Start backend
cd backend
pip install -r requirements.txt
python -m scripts.seed_feeds        # fetch articles
python -m src.ingestion.pipeline    # embed them into Qdrant
uvicorn src.api.main:app --reload

# Start frontend (separate terminal)
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 and ask a question.

### Run the production stack
Five containers: nginx (TLS + static + `/api` and `/mcp` proxy), backend, mcp,
qdrant, certbot. Only nginx publishes ports.
```bash
cp .env.example .env                    # DOMAIN, CERTBOT_EMAIL
cp backend/.env.example backend/.env    # GEMINI_API_KEY, ANTHROPIC_API_KEY
docker compose -f docker-compose.prod.yml up -d --build
```
Certificate bootstrap and crontab install are in the
[root README](../README.md#deployment). Full architecture and rationale in
[Design.md](Design.md#9-deployment).

## Evaluation

25 questions compare Gemini, Claude Haiku and Claude Sonnet on frozen news:
[results](eval/BENCHMARK.md) and [method](eval/SCORING.md). An older, hand-scored eval of the first
OpenAI version is described in [Design.md](Design.md#6-evaluation).

## Tech Stack

| Component | Choice | Why |
|---|---|---|
| Embedding | gemini-embedding-2 (Google, 768 dimensions) | Free tier, isolated behind one module |
| Vector Store | Qdrant (dense + BM25 sparse, RRF fusion) | Native metadata filtering plus hybrid search for named-entity precision |
| Reranking | Cross-encoder (`ms-marco-MiniLM-L-6-v2`, local) | Cleans up fused candidates before generation |
| Article check | Amazon Bedrock Guardrails | Blocks hidden orders before the model reads them |
| Generation | claude-sonnet-5-6, backup gemini-3.5-flash-lite | Best benchmark score, built-in citations; the backup is free |
| Backend | FastAPI (Python) | Async, auto-docs, Python-native |
| Frontend | React + Vite | Polished interactive UI |
| Web tier | nginx | TLS, static serving, `/api` proxy, edge rate limiting |
| Message Broker | RabbitMQ (post-MVP) | Reliable delivery with dead-letter support |
| Database | SQLite | Article deduplication and ingestion tracking |

## Project Status

- [x] Project planning and design
- [x] Ingestion pipeline (RSS → clean text → chunks)
- [x] Embedding + Qdrant storage
- [x] Retrieval with time-weighting
- [x] Generation with citations
- [x] API endpoints
- [x] Web UI
- [x] Automated evals with a published benchmark
- [x] MCP server and Claude Code plugin
- [x] Daily Claude budget
- [x] Article check with Amazon Bedrock Guardrails
- [x] Hybrid retrieval (dense + BM25, RRF) with cross-encoder reranking
- [x] CI (GitHub Actions — backend tests, frontend lint + build)
- [x] Production Docker build — Docker stack, live at
      [trendlens.adil9.tech](https://trendlens.adil9.tech)
- [ ] Event-driven ingestion (RabbitMQ) — still cron-based
- [ ] Scheduled digests
- [ ] UI polish
- [ ] Deploy-on-merge (deployment is still a manual `git pull` on the VPS)
- [ ] Backups for the Qdrant volume and SQLite DB

## Design Document

The full engineering thinking behind this project — every decision,
tradeoff, and deliberate omission — is documented in
[Design.md](Design.md).

## License

MIT

