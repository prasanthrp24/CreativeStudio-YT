import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => {
  // Not VITE_-prefixed: only the dev server needs it, never the browser bundle.
  const env = loadEnv(mode, ".", "");
  const apiProxyTarget = env.DEV_API_PROXY_TARGET || "http://127.0.0.1:8000";
  const port = Number(env.DEV_PORT || 3100);

  return {
    plugins: [react()],
    server: {
      host: "127.0.0.1", // this machine only
      port,
      strictPort: true,
      proxy: {
        "/api": {
          target: apiProxyTarget,
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/api/, ""),
        },
      },
    },
    test: {
      environment: "jsdom",
      setupFiles: ["./src/test/setup.ts"],
      restoreMocks: true,
    },
  };
});
