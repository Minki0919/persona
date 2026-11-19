import { defineConfig } from 'vite';

// 브라우저의 /api 요청을 같은 출처에서 Flask로 전달한다.
const apiTarget = process.env.FACE_API_TARGET || 'http://127.0.0.1:5000';

export default defineConfig({
  server: {
    port: 5173,
    strictPort: true,
    proxy: { '/api': apiTarget },
  },
  preview: {
    proxy: { '/api': apiTarget },
  },
});
