import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

export default defineConfig({
  base: '/preview/',
  plugins: [vue()],
  server: {
    proxy: {
      '^/(?!preview(?:/|$))': { target: 'http://127.0.0.1:8000', ws: true },
    },
  },
})
