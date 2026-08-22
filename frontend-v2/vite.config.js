import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import fs from 'node:fs'
import path from 'node:path'

function localHttpsConfig(env) {
  const keyPath = env.DEV_HTTPS_KEY_PATH
  const certificatePath = env.DEV_HTTPS_CERT_PATH
  if (!keyPath && !certificatePath) return undefined
  if (!keyPath || !certificatePath) {
    throw new Error('DEV_HTTPS_KEY_PATH e DEV_HTTPS_CERT_PATH devem ser configurados juntos.')
  }
  return {
    key: fs.readFileSync(path.resolve(process.cwd(), keyPath)),
    cert: fs.readFileSync(path.resolve(process.cwd(), certificatePath)),
  }
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')

  return {
    plugins: [react()],
    build: { target: 'es2020', sourcemap: mode !== 'production' },
    server: {
      host: env.VITE_DEV_HOST || '127.0.0.1',
      port: 5174,
      https: localHttpsConfig(env),
      proxy: {
        '/api': {
          target: env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000',
          changeOrigin: true,
        },
      },
    },
  }
})
