import { useState } from "react";
import { WINDOWS } from "../data/windows";

const EXAMPLE_QUERIES = [
  "What’s new in AI?",
  "Which startups raised the biggest funding rounds?",
];

export default function QueryInput({ inputRef, onSubmit, loading, timeWindow, onWindowChange }) {
  const [question, setQuestion] = useState("");
  const selected = WINDOWS.findIndex((w) => w.value === timeWindow);

  function submit() {
    if (loading) return;
    const trimmed = question.trim();
    if (trimmed) onSubmit(trimmed, timeWindow);
    else inputRef.current?.focus();
  }

  function handleKeyDown(e) {
    // Enter submits; Shift+Enter adds a newline (natural for a textarea)
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  }

  function handleExampleClick(text) {
    setQuestion(text);
    onSubmit(text, timeWindow);
  }

  // Radio buttons: Tab reaches the chosen one, arrows move between them.
  function handleWindowKeyDown(e) {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const next = (selected + step + WINDOWS.length) % WINDOWS.length;
    onWindowChange(WINDOWS[next].value);
    e.currentTarget.querySelectorAll("button")[next].focus();
  }

  return (
    <>
      <div className="ask-card">
        <label htmlFor="question">Your question</label>
        <textarea
          id="question"
          ref={inputRef}
          placeholder="Ask about recent news trends…"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={handleKeyDown}
          rows={2}
          maxLength={1000}
        />
        <div className="ask-controls">
          <div
            className="window-switch"
            role="radiogroup"
            aria-label="Time window"
            onKeyDown={handleWindowKeyDown}
          >
            <div
              className="window-thumb"
              aria-hidden="true"
              style={{ transform: `translateX(${selected * 100}%)` }}
            />
            {WINDOWS.map((w, i) => (
              <button
                key={w.value}
                type="button"
                role="radio"
                aria-checked={i === selected}
                tabIndex={i === selected ? 0 : -1}
                onClick={() => onWindowChange(w.value)}
              >
                {w.label}
              </button>
            ))}
          </div>
          <button type="button" className="btn btn-blue ask-btn" onClick={submit} disabled={loading}>
            {loading ? "Searching…" : "Ask TrendLens"}
          </button>
        </div>
      </div>

      <div className="example-chips" role="group" aria-label="Example questions">
        {EXAMPLE_QUERIES.map((q) => (
          <button
            key={q}
            type="button"
            className="example-chip"
            onClick={() => handleExampleClick(q)}
            disabled={loading}
          >
            {q}
          </button>
        ))}
      </div>
    </>
  );
}
