import { useEffect, useState } from "react";
import CitationList from "./CitationList";
import { WINDOWS } from "../data/windows";
import { parseAnswer, renderText } from "../utils/formatAnswer";

const spanOf = (timeWindow) => WINDOWS.find((w) => w.value === timeWindow).span;

export function LoadingPanel({ question, timeWindow }) {
  const steps = [`Searching ${spanOf(timeWindow)}`, "Picking the best five passages", "Writing the answer"];
  const [step, setStep] = useState(0);

  // The API sends no progress, so these follow the usual timing of an answer
  // and wait on the last step.
  useEffect(() => {
    const timers = [setTimeout(() => setStep(1), 1200), setTimeout(() => setStep(2), 3200)];
    return () => timers.forEach(clearTimeout);
  }, []);

  return (
    <div className="panel-message">
      <h2 className="question-title">{question}</h2>
      <p className="loading-step">{steps[step]}</p>
      <div className="scan-lines" aria-hidden="true">
        {["92%", "78%", "86%", "64%", "73%"].map((width, i) => (
          <div className="scan-line" key={width} style={{ width }}>
            <div style={{ animationDelay: `${i * 0.12}s` }} />
          </div>
        ))}
      </div>
    </div>
  );
}

export function ErrorPanel({ error, onRetry }) {
  return (
    <div className="panel-message" role="alert">
      <h2 className="question-title">{error.title}</h2>
      <p className="panel-text">{error.text}</p>
      <button type="button" className="btn btn-blue" onClick={onRetry}>
        Try again
      </button>
    </div>
  );
}

export default function AnswerPanel({ result, onAskAgain }) {
  const { question, answer, sources, timeWindow, isSample } = result;
  // Links of the articles to light up, set from a citation or from a source.
  const [active, setActive] = useState([]);
  const blocks = parseAnswer(answer, sources);

  if (!sources.length) {
    return (
      <div className="panel-message">
        <h2 className="question-title">{question}</h2>
        {blocks.map((block, i) => (
          <p className="panel-text" key={i}>{renderText(block.text, 0.25)}</p>
        ))}
        <button type="button" className="btn btn-blue" onClick={onAskAgain}>
          Ask something else
        </button>
      </div>
    );
  }

  const points = blocks.map((block, i) => (
    <li className="point" key={i}>
      <p>{renderText(block.text, 0.25 + i * 0.45)}</p>
      {block.cites.length > 0 && (
        <div className="cites">
          {block.cites.map((cite) => (
            <button
              key={cite.urls[0]}
              type="button"
              className={`cite${cite.urls.some((u) => active.includes(u)) ? " is-active" : ""}`}
              aria-label={`Go to source: ${cite.label}`}
              onMouseEnter={() => setActive(cite.urls)}
              onMouseLeave={() => setActive([])}
              onFocus={() => setActive(cite.urls)}
              onBlur={() => setActive([])}
              onClick={() => document.getElementById(`source-${cite.urls[0]}`)?.focus()}
            >
              {cite.label}
            </button>
          ))}
        </div>
      )}
    </li>
  ));

  return (
    <div className="answer">
      <div className="answer-head">
        <h2 className="question-title">{question}</h2>
        <p>
          {isSample
            ? "Sample answer from our December 2026 test run"
            : `Answered from ${spanOf(timeWindow)} of news`}
        </p>
      </div>
      <div className="answer-columns">
        <ul className="points">{points}</ul>
        <CitationList sources={sources} active={active} onActivate={setActive} />
      </div>
    </div>
  );
}
