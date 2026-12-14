/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Base path or URL of the backend API, as seen by the browser. Default: "/api". */
  readonly VITE_API_BASE_URL?: string;
  /** Link shown for the interactive API documentation. */
  readonly VITE_API_DOCS_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
