import { fileURLToPath, URL } from 'node:url'

import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import vueDevTools from 'vite-plugin-vue-devtools'

import AutoImport from 'unplugin-auto-import/vite'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'

// https://vite.dev/config/
export default defineConfig(({ mode }) => ({
  envDir: fileURLToPath(new URL('..', import.meta.url)),
  envPrefix: mode === 'development' ? ['VITE_API_BASE_URL', 'VITE_DEV_SEED_PASSWORD'] : 'VITE_API_BASE_URL',
  server: {
    host: '0.0.0.0',
    fs: {
      allow: [fileURLToPath(new URL('.', import.meta.url))],
    },
  },
  preview: { host: '0.0.0.0' },
  plugins: [
    vue(),
    ...(mode === 'development' ? [vueDevTools()] : []),
    
    AutoImport({
      resolvers: [ElementPlusResolver()],
    }),
    Components({
      resolvers: [ElementPlusResolver()],
    }),
  ],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url))
    },
  },
}))
