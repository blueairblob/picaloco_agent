/// <reference types="vitest/config" />
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// base './' so the built index.html works when pywebview loads it from disk (file://).
export default defineConfig({
  base: './',
  plugins: [react(), tailwindcss()],
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test-setup.ts'],
    globals: true,
    // The repo lives on a Windows drive mounted into WSL (/mnt/d), where cold worker start-up is
    // slow enough to hit vitest's worker timeout when several start at once.
    fileParallelism: false,
    isolate: false,
  },
})
