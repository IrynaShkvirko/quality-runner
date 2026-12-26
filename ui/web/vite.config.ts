import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react()],
  // The server's content policy allows only its own files, so nothing is inlined as a data: URL.
  build: { assetsInlineLimit: 0 },
  // `npm run dev` beside `python3 ui/ui_server.py`: the API calls go to the server under its own host name.
  server: { proxy: { '/api': { target: 'http://127.0.0.1:8765', changeOrigin: true } } },
  test: { environment: 'jsdom' },
});
