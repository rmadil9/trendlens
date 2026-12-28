import { useEffect, useRef, useState } from "react";

const FLOW = [
  ["Your AI app", "Claude Code, for example. It writes the answer."],
  ["MCP server", "Offers three read-only tools."],
  ["Same search", "The search this website uses."],
  ["Vector store", "The same articles, up to 30 days old."],
];

const TOOLS = [
  ["search_news", "Finds passages by meaning and exact words, for the last day, week or month."],
  ["get_article", "Returns the opening of one article and its link."],
  ["list_sources", "Lists the outlets and how fresh their news is."],
];

function CopyLine({ text }) {
  const [label, setLabel] = useState("Copy");
  const timer = useRef(0);
  useEffect(() => () => clearTimeout(timer.current), []);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setLabel("Copied");
    } catch {
      setLabel("Failed"); // the browser can refuse; the text can still be selected
    }
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setLabel("Copy"), 1800);
  }

  return (
    <div className="copy-line">
      <code>{text}</code>
      <button type="button" onClick={copy} aria-label={`${label}: ${text}`}>
        {label}
      </button>
    </div>
  );
}

export default function McpBand() {
  return (
    <div className="mcp" id="mcp">
      <div className="section-inner">
        <div className="mcp-head">
          <h3>Or ask from your own AI app</h3>
          <p>
            TrendLens is also an MCP server. MCP is a standard way for AI apps to use outside tools,
            so Claude Code can search this news by itself. No API key needed.
          </p>
        </div>

        <ol className="mcp-flow">
          {FLOW.map(([name, text]) => (
            <li key={name}>
              <h4>{name}</h4>
              <p>{text}</p>
            </li>
          ))}
        </ol>

        <div className="mcp-columns">
          <div>
            <h4 className="mcp-label">The three tools</h4>
            <dl className="mcp-tools">
              {TOOLS.map(([name, text]) => (
                <div key={name}>
                  <dt><code>{name}</code></dt>
                  <dd>{text}</dd>
                </div>
              ))}
            </dl>
          </div>
          <div className="mcp-connect">
            <h4 className="mcp-label">In Claude Code</h4>
            <CopyLine text="/plugin marketplace add rmadil9/trendlens" />
            <CopyLine text="/plugin install trendlens@trendlens" />
            <h4 className="mcp-label">In any other MCP app</h4>
            <CopyLine text="https://trendlens.adil9.tech/mcp" />
          </div>
        </div>
      </div>
    </div>
  );
}
