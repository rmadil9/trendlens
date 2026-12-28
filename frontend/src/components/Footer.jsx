export default function Footer({ onAsk }) {
  return (
    <footer className="footer">
      <div className="footer-inner">
        <div>
          <p className="footer-name">TrendLens</p>
          <p>
            Built with FastAPI, React and Qdrant. Code on{" "}
            <a href="https://github.com/rmadil9/trendlens" target="_blank" rel="noopener noreferrer">
              GitHub
            </a>
            .
          </p>
        </div>
        <button type="button" className="btn btn-yellow" onClick={onAsk}>
          Ask a question
        </button>
      </div>
    </footer>
  );
}
