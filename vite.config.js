import { defineConfig } from 'vite';

export default defineConfig({
  appType: 'spa',
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8000',
      // Photographs live in the Python app, not the Vite root.
      '/photos': 'http://127.0.0.1:8000',
    },
  },
  build: {
    outDir: 'dist', emptyOutDir: true,
    rollupOptions: {
      input: { landing: 'index.html', console: 'console.html' },
      output: { manualChunks: { charts: ['recharts'] } },
    },
  },
  // vite dev serves / -> index.html; map /app to the console entry so the
  // "Buka konsol" link works in `npm run dev` too.
  plugins: [{
    name: 'console-route',
    configureServer(server) {
      server.middlewares.use((req, _res, next) => {
        if (req.url === '/app' || req.url === '/app/' || req.url.startsWith('/app?') || req.url.startsWith('/app#')) {
          req.url = '/console.html';
        }
        next();
      });
    },
  }],
});
