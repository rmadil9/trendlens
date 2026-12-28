import { WINDOWS } from "../data/windows";

const FEEDS = ["The Verge", "TechCrunch", "Ars Technica", "Wired", "MIT Technology Review", "Hacker News"]
  .map((name, i) => ({
    name,
    timing: { animationDuration: `${3.4 + ((i * 5) % 4) * 0.5}s`, animationDelay: `${-i * 0.9}s` },
  }));

function IngestPicture() {
  return (
    <div className="picture ingest" aria-hidden="true">
      <div className="ingest-feeds">
        {FEEDS.map((f) => (
          <div className="ingest-feed" key={f.name}>
            <span>{f.name}</span>
            <div className="ingest-track">
              <div className="ingest-slip" style={f.timing}>
                <div />
              </div>
            </div>
          </div>
        ))}
      </div>
      <div className="ingest-box">
        {FEEDS.map((f) => (
          <div key={f.name} style={f.timing} />
        ))}
      </div>
    </div>
  );
}

// An illustration, not live data: dots are articles per day for 30 days, rings
// are the five best passages, as [day, height].
const ARTICLES_PER_DAY = [4, 6, 5, 3, 2, 5, 7, 6, 8, 5, 3, 2, 6, 7, 5, 8, 6, 3, 2, 5, 8, 7, 6, 9, 4, 3, 6, 8, 7, 9];
const BEST_PASSAGES = {
  today: [[29, 1], [29, 3], [29, 4], [29, 6], [29, 8]],
  week: [[23, 5], [25, 1], [27, 6], [28, 3], [29, 7]],
  month: [[3, 1], [8, 6], [15, 3], [23, 7], [28, 4]],
};
const DOT = 18; // px between dots

function RetrievePicture({ timeWindow, onWindowChange }) {
  const { days } = WINDOWS.find((w) => w.value === timeWindow);
  return (
    <div className="picture retrieve">
      <div className="retrieve-chart" aria-hidden="true">
        {ARTICLES_PER_DAY.map((count, day) => (
          <div
            key={day}
            className={`retrieve-day${day >= 30 - days ? " is-on" : ""}`}
            style={{ height: count * DOT, transitionDelay: `${(29 - day) * 0.014}s` }}
          />
        ))}
        {BEST_PASSAGES[timeWindow].map(([day, height], i) => (
          <div
            key={i}
            className="retrieve-ring"
            style={{
              left: `${((day + 0.5) / 30) * 100}%`,
              bottom: height * DOT - 1,
              transitionDelay: `${i * 0.05}s`,
            }}
          />
        ))}
      </div>
      <div className="retrieve-windows" role="group" aria-label="Try a time window">
        {WINDOWS.map((w) => (
          <button
            key={w.value}
            type="button"
            aria-pressed={w.value === timeWindow}
            onClick={() => onWindowChange(w.value)}
          >
            {w.label}
          </button>
        ))}
      </div>
    </div>
  );
}

// [line width, marker start, marker width]
const LINES = [
  ["88%", "12%", "46%"],
  ["74%", "40%", "44%"],
  ["86%", "4%", "38%"],
  ["66%", "30%", "52%"],
  ["80%", "22%", "40%"],
];

function AnswerPicture() {
  return (
    <div className="picture write" aria-hidden="true">
      {LINES.map(([width, left, marker], i) => {
        const animationDelay = `${i * 0.35}s`;
        return (
          <div className="write-line" key={width}>
            <div className="write-text" style={{ width }}>
              <div className="write-marker" style={{ left, width: marker, animationDelay }} />
              <div className="write-ink" />
            </div>
            <div className="write-number" style={{ animationDelay }}>{i + 1}</div>
          </div>
        );
      })}
    </div>
  );
}

function Step({ title, text, children }) {
  return (
    <div className="step">
      {children}
      <div>
        <h3>{title}</h3>
        <p>{text}</p>
      </div>
    </div>
  );
}

export default function HowItWorks({ timeWindow, onWindowChange }) {
  return (
    <section className="how" id="how-it-works">
      <div className="section-inner">
        <h2 className="section-title">How it works</h2>
        <div className="steps">
          <Step
            title="1. Ingest"
            text="Tech news from six RSS sources is fetched, cleaned and embedded on a schedule."
          >
            <IngestPicture />
          </Step>
          <Step
            title="2. Retrieve"
            text="Your question is matched against recent articles, filtered by the time window you pick. The best five passages go on."
          >
            <RetrievePicture timeWindow={timeWindow} onWindowChange={onWindowChange} />
          </Step>
          <Step
            title="3. Answer"
            text="Claude writes an answer from those articles, searches again if something is missing, and cites its sources."
          >
            <AnswerPicture />
          </Step>
        </div>
      </div>
    </section>
  );
}
