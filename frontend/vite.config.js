import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// In development the Django API runs on :8001 and Vite proxies /api to it.
// In production Django serves the built files from frontend/dist.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { '/api': 'http://127.0.0.1:8001' },
  },
})
