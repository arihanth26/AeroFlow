import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';
// Relative base plus hash routes: works at any GitHub Pages path, and refresh never 404s.
export default defineConfig({ base: './', plugins: [react()] });
