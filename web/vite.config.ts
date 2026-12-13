import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// The FastAPI server (uvicorn) serves the built app at /app and the API at /api.
// In dev, Vite proxies API calls to it so there are no CORS problems.
const API_TARGET = process.env.MICROCRAFT_API || 'http://127.0.0.1:8010';

export default defineConfig({
  // Served at /app by uvicorn locally; the Vercel build sets VITE_BASE=/.
  base: process.env.VITE_BASE || '/app/',
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: API_TARGET, changeOrigin: true },
      '/health': { target: API_TARGET, changeOrigin: true },
    },
  },
  build: { chunkSizeWarningLimit: 700 },
});
