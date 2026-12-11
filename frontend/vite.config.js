import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { createReadStream, statSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const OUT = path.join(ROOT, 'static_build/out')      // `invoke build` output
const IMAGES = path.join(ROOT, 'backend/app/images') // served from outside the release, like the host

const TYPES = {
  '.json': 'application/json', '.webp': 'image/webp', '.html': 'text/html',
  '.db': 'application/octet-stream', '.xml': 'application/xml',
}

// Serve the card data the way OpenBSD httpd does in production: static files
// from the build, images from their own tree. Run `invoke build` first.
function staticCardData() {
  const handler = (req, res, next) => {
    const url = decodeURIComponent((req.url || '').split('?')[0])
    let file = null
    if (url.startsWith('/images/')) file = path.join(IMAGES, url.slice('/images/'.length))
    else if (url.startsWith('/data/') || url.startsWith('/cards/') ||
             url.startsWith('/api/cards/') || url.startsWith('/api/images/') ||
             url.startsWith('/browse/')) file = path.join(OUT, url)
    if (!file || !file.startsWith(ROOT)) return next()
    try {
      if (!statSync(file).isFile()) return next()
    } catch {
      res.statusCode = 404
      return res.end('not found (run `invoke build`?)')
    }
    res.setHeader('Content-Type', TYPES[path.extname(file)] || 'application/octet-stream')
    createReadStream(file).pipe(res)
  }
  return {
    name: 'static-card-data',
    configureServer: (server) => { server.middlewares.use(handler) },
    configurePreviewServer: (server) => { server.middlewares.use(handler) },
  }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), staticCardData()],

  // Shared lists and submissions still need the old backend (or, later,
  // decks.get-diced.com). Everything else is served by the plugin above.
  server: {
    proxy: {
      '/api/shared-lists': 'http://localhost:8000',
      '/api/submissions': 'http://localhost:8000',
    },
  },
  preview: {
    proxy: {
      '/api/shared-lists': 'http://localhost:8000',
      '/api/submissions': 'http://localhost:8000',
    },
  },
})
