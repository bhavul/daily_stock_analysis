import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    react({
      babel: {
        plugins: [['babel-plugin-react-compiler']],
      },
    }),
  ],
  server: {
    host: '0.0.0.0',  // Allow public access
    port: 5173,       // Default port
  },
  build: {
    // Bundle output to the project root's static folder
    outDir: path.resolve(__dirname, '../../static'),
    emptyOutDir: true,
  },
})
