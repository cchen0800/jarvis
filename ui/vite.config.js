import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { viteSingleFile } from 'vite-plugin-singlefile'

// One self-contained HTML file, committed to web/. That is deliberate: the Mini
// runs a stdlib Python server with no node on it, and every other page in this
// repo is a single file it can serve and bake the token into. Building here on
// the Air and committing the artifact keeps the deploy exactly as simple as it
// was, while still letting the UI use React and Framer Motion.
export default defineConfig({
  plugins: [react(), viteSingleFile()],
  build: {
    outDir: '../web',
    emptyOutDir: false,          // web/ holds the other pages; never wipe it
    assetsInlineLimit: 100000000, // inline the pet plates as data URIs
    cssCodeSplit: false,
    rollupOptions: { output: { entryFileNames: 'os.js' } },
  },
})
