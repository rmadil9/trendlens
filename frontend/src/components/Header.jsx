import Logo from "./Logo";
import HeadlineLens from "./HeadlineLens";

// `children` is the question form.
export default function Header({ children }) {
  return (
    <header className="header">
      <nav className="nav" aria-label="Main">
        <a className="nav-brand" href="#ask">
          <Logo />
          <span>TrendLens</span>
        </a>
        <div className="nav-links">
          <a href="#how-it-works">How it works</a>
          <a href="#architecture">Architecture</a>
          <a href="https://github.com/rmadil9/trendlens" target="_blank" rel="noopener noreferrer">
            GitHub
          </a>
        </div>
      </nav>

      <div className="hero">
        <div className="hero-ask" id="ask">
          <h1>Ask what’s happening in tech, right now.</h1>
          <p className="hero-lead">
            Ask a question about tech news. Get one short answer, with every source cited.
          </p>
          {children}
        </div>
        <HeadlineLens />
      </div>
    </header>
  );
}
