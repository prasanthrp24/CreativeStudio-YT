import { BackendStatus } from "./components/BackendStatus";
import { useBackendHealth } from "./hooks/useBackendHealth";

const API_DOCS_URL = import.meta.env.VITE_API_DOCS_URL ?? "http://localhost:8000/docs";

export function App() {
  const { state, refresh } = useBackendHealth();

  return (
    <main className="page">
      <header className="hero">
        <p className="hero__eyebrow">CreatorStudio AI</p>
        <h1>Research. Create. Produce. Grow.</h1>
        <p className="hero__lead">
          A local-first studio for researching, writing and producing original YouTube videos.
        </p>
      </header>

      <BackendStatus state={state} onRetry={refresh} />

      <footer className="footer">
        <p>
          This is the development scaffold. Studio features are not available yet.{" "}
          <a href={API_DOCS_URL} target="_blank" rel="noreferrer">
            API documentation
          </a>
        </p>
      </footer>
    </main>
  );
}
