import react from '@vitejs/plugin-react'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'

const shared = fileURLToPath(new URL('../shared', import.meta.url))

// Tile-free app. /api is proxied to the BFF (mock for now) so no credentials or CORS in the browser.
export default defineConfig({
  plugins: [react()],
  resolve: { alias: { '@shared': shared + '/src', '@design': shared + '/design' } },
  server: {
    port: 5173,
    fs: { allow: ['..'] },
    proxy: { '/api': { target: 'http://localhost:8000', changeOrigin: true } },
  },
})
