const ARCH_POINTS = [
  { label: "Backend", text: "FastAPI (Python), async, serves the query API." },
  { label: "Vector store", text: "Qdrant with native metadata filtering for time-weighted retrieval." },
  { label: "Embeddings", text: "Gemini gemini-embedding-2, isolated behind one module." },
  { label: "Article check", text: "Amazon Bedrock Guardrails drops articles that carry hidden orders for the AI." },
  { label: "Generation", text: "Claude Sonnet 5.6 with tool use and built-in citations. Gemini takes over if Claude is unavailable." },
  { label: "Metadata & dedup", text: "SQLite tracks articles and ingestion state." },
  { label: "Scheduling", text: "Cron jobs read the RSS feeds and index new articles every hour." },
];

export default function Architecture() {
  return (
    <section className="architecture" id="architecture">
      <div className="section-inner">
        <h2 className="section-heading">Architecture</h2>
        <div className="arch-grid">
          {ARCH_POINTS.map((p) => (
            <div className="arch-row" key={p.label}>
              <span className="arch-label">{p.label}</span>
              <span className="arch-text">{p.text}</span>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
