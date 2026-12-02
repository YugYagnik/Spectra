import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// During development every request to /api is forwarded to the FastAPI backend,
// so the browser sees one origin and no CORS configuration is needed.
// Override the target with SPECTRA_API_PROXY_TARGET (see README.md).
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const target = env.SPECTRA_API_PROXY_TARGET || "http://127.0.0.1:8000";
  return {
    plugins: [react()],
    server: {
      port: 5173,
      strictPort: true,
      proxy: { "/api": { target, changeOrigin: false } },
    },
    preview: {
      port: 4173,
      proxy: { "/api": { target, changeOrigin: false } },
    },
  };
});
