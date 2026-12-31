import { defineConfig } from 'vite'

export default defineConfig({
  // Only npm run build publishes to the shared lab. Plain Vite builds stay in web/dist.
  build: { outDir: 'dist' },
})
