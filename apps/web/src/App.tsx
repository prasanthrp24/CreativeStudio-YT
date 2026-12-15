import { BackendStatus } from "./components/BackendStatus";
import { ResearchPage } from "./components/ResearchPage";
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

      {state.kind === "connected" && <ResearchPage />}

      <footer className="footer">
        <p>
          Research is available. Scripts, storyboards and editing come later.{" "}
          <a href={API_DOCS_URL} target="_blank" rel="noreferrer">
            API documentation
          </a>
        </p>
      </footer>
    </main>
  );
}
