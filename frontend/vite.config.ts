import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

const managedPort = process.env.NEXUSRAG_VITE_PORT

export default defineConfig({
  cacheDir: managedPort && /^\d{1,5}$/.test(managedPort)
    ? `node_modules/.vite-nexusrag-${managedPort}`
    : undefined,
  plugins: [react(), tailwindcss()],
  // Tailwind runs through its Vite plugin. Keep PostCSS config local to this project.
  css: { postcss: { plugins: [] } },
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
  },
  test: {
    environment: 'jsdom',
    unstubGlobals: true,
    unstubEnvs: true,
  },
})
