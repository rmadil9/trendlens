import { useRef, useState } from "react";
import { postQuery } from "./api/client";
import Header from "./components/Header";
import QueryInput from "./components/QueryInput";
import AnswerPanel, { ErrorPanel, LoadingPanel } from "./components/AnswerPanel";
import HowItWorks from "./components/HowItWorks";
import Architecture from "./components/Architecture";
import Footer from "./components/Footer";
import { SAMPLE } from "./data/sampleAnswer";
import { scrollToElement } from "./utils/motion";
import "./App.css";

// fetch() throws a TypeError when no reply came at all. Any other error carries
// the server's own message, which says more than we can.
function describeError(err) {
  if (err instanceof TypeError) {
    return {
      title: "TrendLens can’t reach its server",
      text: "Your question is still in the box. Check your connection, then try again.",
    };
  }
  return { title: "No answer this time", text: err.message };
}

export default function App() {
  // The window picked in the form. `asked` keeps the one a question was sent with.
  const [timeWindow, setTimeWindow] = useState("today");
  const [asked, setAsked] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState({ ...SAMPLE, isSample: true });
  const inputRef = useRef(null);
  const answerRef = useRef(null);

  async function handleQuery(question, window) {
    setAsked({ question, timeWindow: window });
    setLoading(true);
    setError(null);
    requestAnimationFrame(() => scrollToElement(answerRef.current));

    try {
      const { answer, sources } = await postQuery(question, window);
      setResult({ question, answer, sources, timeWindow: window });
    } catch (err) {
      setError(describeError(err));
    } finally {
      setLoading(false);
    }
  }

  function focusQuestion() {
    scrollToElement(inputRef.current, "center");
    inputRef.current?.focus({ preventScroll: true });
  }

  let panel;
  if (loading) panel = <LoadingPanel {...asked} />;
  else if (error) {
    panel = <ErrorPanel error={error} onRetry={() => handleQuery(asked.question, asked.timeWindow)} />;
  } else panel = <AnswerPanel result={result} onAskAgain={focusQuestion} />;

  return (
    <>
      <Header>
        <QueryInput
          inputRef={inputRef}
          onSubmit={handleQuery}
          loading={loading}
          timeWindow={timeWindow}
          onWindowChange={setTimeWindow}
        />
      </Header>
      <main>
        <section className="answer-section" ref={answerRef} aria-live="polite" aria-busy={loading}>
          <div className="answer-inner">{panel}</div>
        </section>
        <HowItWorks timeWindow={timeWindow} onWindowChange={setTimeWindow} />
        <Architecture />
      </main>
      <Footer onAsk={focusQuestion} />
    </>
  );
}
