import McpBand from "./McpBand";

const EVERY_HOUR = [
  ["Scheduling", "Cron jobs read the RSS feeds and index new articles every hour."],
  ["Metadata and dedup", "SQLite tracks articles and ingestion state."],
  ["Embeddings", "Gemini gemini-embedding-2, isolated behind one module."],
];

const EVERY_QUESTION = [
  ["Backend", "FastAPI (Python), async, serves the query API."],
  ["Article check", "Amazon Bedrock Guardrails drops articles that carry hidden orders for the AI."],
  ["Generation", "Claude Sonnet 5.6 with tool use and built-in citations. Gemini takes over if Claude is unavailable."],
];

function Pipeline({ title, parts, className }) {
  return (
    <div className={`pipeline ${className}`}>
      <h3>{title}</h3>
      <div className="pipeline-parts">
        <div className="pipeline-rail" aria-hidden="true">
          <div />
        </div>
        {parts.map(([name, text]) => (
          <div key={name}>
            <h4>{name}</h4>
            <p>{text}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

function VectorStore() {
  return (
    <div className="store">
      <svg
        viewBox="0 0 320 250"
        role="img"
        aria-label="Articles flow into the vector store every hour and out of it for every question"
      >
        <path d="M0 128H64M256 128H320" stroke="#C9CCE2" strokeWidth="4" />
        <rect className="store-in" x="-14" y="119" width="22" height="18" rx="4" fill="#2A34D6" />
        <rect className="store-out" x="252" y="119" width="22" height="18" rx="4" fill="#12142B" />
        <path d="M60 44V206C60 224 105 238 160 238S260 224 260 206V44Z" fill="#2A34D6" />
        <path d="M200 60V234C236 229 260 219 260 206V44Z" fill="#1B2399" />
        <path
          d="M60 98C60 116 105 130 160 130S260 116 260 98M60 152C60 170 105 184 160 184S260 170 260 152"
          fill="none"
          stroke="#fff"
          strokeWidth="4"
        />
        <ellipse cx="160" cy="44" rx="100" ry="32" fill="#FFD93B" />
        <g fill="#12142B">
          <circle cx="120" cy="42" r="6" />
          <circle cx="150" cy="54" r="6" />
          <circle cx="168" cy="33" r="6" />
          <circle cx="202" cy="47" r="6" />
        </g>
      </svg>
      <div>
        <h4>Vector store</h4>
        <p>Qdrant with native metadata filtering for time-weighted retrieval.</p>
      </div>
    </div>
  );
}

export default function Architecture() {
  return (
    <section className="architecture" id="architecture">
      <div className="section-inner">
        <h2 className="section-title">Architecture</h2>
        <div className="arch-columns">
          <Pipeline title="Every hour" parts={EVERY_HOUR} className="is-hourly" />
          <VectorStore />
          <Pipeline title="Every question" parts={EVERY_QUESTION} className="is-question" />
        </div>
      </div>
      <McpBand />
    </section>
  );
}
