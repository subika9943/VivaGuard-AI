
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    host: true,
    allowedHosts: [
      'incentive-comedy-general-viewer.trycloudflare.com',
      'shade-residential-extract-polyphonic.trycloudflare.com',
      'athens-green-experts-soa.trycloudflare.com',
      'leo-halloween-exceed-ctrl.trycloudflare.com',
      'tumor-electoral-inbox-tail.trycloudflare.com',
      'spine-snowboard-ongoing-papers.trycloudflare.com',
      'processed-fluid-among-mating.trycloudflare.com',
      'synthesis-not-success-changed.trycloudflare.com',
      'reliable-roads-fibre-ctrl.trycloudflare.com',
      'frederick-marc-nose-remedy.trycloudflare.com',
      'idaho-unsubscribe-reasoning-swimming.trycloudflare.com',
    ],
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/ws': {
        target: 'ws://127.0.0.1:8000',
        ws: true,
      },
      '/health': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
