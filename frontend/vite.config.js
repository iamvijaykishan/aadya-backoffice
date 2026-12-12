import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': process.env.API_ORIGIN || 'http://localhost:8787' } },
  build: { outDir: 'dist', assetsDir: 'assets', sourcemap: false }
})
