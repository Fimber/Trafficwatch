import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      // ws: true forwards WebSocket upgrades (e.g. /api/ws) — do not use a separate ws:// target.
      '/api':       { target: 'http://127.0.0.1:8000', changeOrigin: true, ws: true },
      '/snapshots': { target: 'http://127.0.0.1:8000', changeOrigin: true },
    },
  },
})
