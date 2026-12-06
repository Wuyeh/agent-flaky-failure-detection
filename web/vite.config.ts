import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// base './' keeps the build working under any GitHub Pages path
export default defineConfig({ plugins: [react()], base: './' })
