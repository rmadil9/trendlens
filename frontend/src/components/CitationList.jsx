import { formatDate } from "../utils/formatDate";

export default function CitationList({ sources, active, onActivate }) {
  return (
    <div className="sources">
      <h3>Sources</h3>
      <ol>
        {sources.map((s) => (
          <li key={s.url}>
            <a
              id={`source-${s.url}`}
              href={s.url}
              target="_blank"
              rel="noopener noreferrer" // the new tab must not control this one
              className={active.includes(s.url) ? "is-active" : undefined}
              onMouseEnter={() => onActivate([s.url])}
              onMouseLeave={() => onActivate([])}
              onFocus={() => onActivate([s.url])}
              onBlur={() => onActivate([])}
            >
              <span className="source-title">{s.title}</span>
              <span className="source-meta">
                <strong>{s.source}</strong>
                <span>{formatDate(s.published_at, { year: true })}</span>
              </span>
            </a>
          </li>
        ))}
      </ol>
    </div>
  );
}
