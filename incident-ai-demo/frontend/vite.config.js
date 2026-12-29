import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import queue from "./queue.js";
import monitor from "./monitor.js";

// Forwards /adk/* to the ADK API server so the browser never makes a
// cross-origin request. The ADK server rejects requests whose Origin header
// isn't its own, so the proxy rewrites Origin to the server's address. The
// server's cross-origin protection stays on; no --allow_origins flag is needed.
// Start the server first:  python server.py   (run from agent-backend/)
const ADK_TARGET = process.env.ADK_TARGET || "http://localhost:8000";

export default defineConfig({
  plugins: [react(), monitor, queue],
  server: {
    port: 5173,
    proxy: {
      "/adk": {
        target: ADK_TARGET,
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/adk/, ""),
        configure: (proxy) => {
          proxy.on("proxyReq", (proxyReq) => {
            if (proxyReq.getHeader("origin")) {
              proxyReq.setHeader("origin", ADK_TARGET);
            }
          });
        },
      },
    },
  },
});
