import { formatDate, isoDate } from "./formatDate";

const BRACKETS = /\s*\[([^\]]+)\]/g;
const BOLD = /(\*\*[^*]+\*\*)/g;

// Claude's answers cite by number: [1]. Gemini's cite by name and date:
// [TechCrunch, 2026-12-07; The Verge, 2026-12-07]. Returns the matching sources.
function findSources(reference, sources) {
  if (/^\d+$/.test(reference)) {
    const source = sources[Number(reference) - 1];
    return source ? [source] : [];
  }
  return sources.filter((s) => reference === `${s.source}, ${isoDate(s.published_at)}`);
}

// Takes the citations out of one line. Brackets that match no source are not
// citations we can link, so they stay in the text.
function splitCitations(line, sources) {
  const cites = [];
  const text = line.replace(BRACKETS, (whole, inside) => {
    const unknown = [];
    for (const reference of inside.split(";").map((r) => r.trim())) {
      const found = findSources(reference, sources);
      if (!found.length) {
        unknown.push(reference);
        continue;
      }
      const urls = found.map((s) => s.url);
      if (!cites.some((c) => c.urls[0] === urls[0])) {
        cites.push({ label: `${found[0].source}, ${formatDate(found[0].published_at)}`, urls });
      }
    }
    if (unknown.length === inside.split(";").length) return whole;
    return unknown.length ? ` [${unknown.join("; ")}]` : "";
  });
  return { text, cites };
}

// Turns the API's markdown-ish text into blocks, one per line: { text, cites }.
export function parseAnswer(answer, sources) {
  return answer
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => splitCitations(line.replace(/^[-*]\s+/, ""), sources));
}

// Renders **bold**. The first bold phrase also gets the yellow marker, which
// starts after `markerDelay` seconds.
export function renderText(text, markerDelay) {
  const parts = text.split(BOLD).filter(Boolean);
  const isBold = (part) => part.length > 4 && part.startsWith("**") && part.endsWith("**");
  const first = parts.findIndex(isBold);

  return parts.map((part, i) => {
    if (!isBold(part)) return part;
    if (i !== first) return <strong key={i}>{part.slice(2, -2)}</strong>;
    return (
      <strong key={i} className="marker" style={{ animationDelay: `${markerDelay}s` }}>
        {part.slice(2, -2)}
      </strong>
    );
  });
}
