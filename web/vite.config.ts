import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    // Vite blocks unrecognized Host headers by default (DNS-rebinding
    // protection) — the Cloudflare quick tunnel serves the app from a
    // random *.trycloudflare.com subdomain each run, so it needs to be
    // allow-listed or every request gets rejected.
    allowedHosts: ['.trycloudflare.com'],
    proxy: {
      '/api': {
        target: 'http://localhost:4000',
        changeOrigin: true,
      },
    },
  },
})
