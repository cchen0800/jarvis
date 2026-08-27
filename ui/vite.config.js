import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { viteSingleFile } from 'vite-plugin-singlefile'
import { resolve } from 'node:path'

// ONE self-contained HTML file, committed as web/os.html. That is deliberate:
// the Mini runs a stdlib Python server with no node on it, and every other page
// in this repo is a single file it can serve and bake the token into. Building
// here on the Air and committing the artifact keeps the deploy exactly as
// simple as it was, while still letting the UI use React and Framer Motion.
//
// The entry is named os.html on purpose. Vite names its output after the entry,
// and an entry called index.html silently overwrote web/index.html: the phone
// panel: the first time this ran. emptyOutDir stays false for the same reason:
// web/ holds four other hand-written pages and the icons.
export default defineConfig({
  plugins: [react(), viteSingleFile()],
  build: {
    outDir: '../web',
    emptyOutDir: false,
    assetsInlineLimit: 100000000, // inline the pet plate as a data URI
    cssCodeSplit: false,
    rollupOptions: {
      input: resolve(import.meta.dirname, 'os.html'),
      output: { entryFileNames: 'os.js' },
    },
  },
})
