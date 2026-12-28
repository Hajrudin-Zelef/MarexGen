import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// Config unique Vite (build) + Vitest (tests, environnement DOM).
export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
  },
})
