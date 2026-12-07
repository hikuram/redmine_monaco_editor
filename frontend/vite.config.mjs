import { defineConfig } from 'vite';
import { fileURLToPath } from 'node:url';
import { readFileSync } from 'node:fs';

const root = fileURLToPath(new URL('../', import.meta.url));
const pkg = JSON.parse(readFileSync(new URL('../package.json', import.meta.url), 'utf8'));

export default defineConfig({
  root,
  base: './',
  publicDir: false,
  define: { __MONACO_BUILD_VERSION__: JSON.stringify(pkg.dependencies['monaco-editor']) },
  worker: { format: 'es' },
  build: {
    target: 'es2022',
    outDir: '.monaco-build',
    emptyOutDir: true,
    cssCodeSplit: false,
    modulePreload: { polyfill: false },
    assetsInlineLimit: 0,
    sourcemap: false,
    rollupOptions: {
      input: fileURLToPath(new URL('./monaco-entry.js', import.meta.url)),
      preserveEntrySignatures: 'strict',
      output: {
        entryFileNames: 'monaco.js',
        chunkFileNames: 'chunks/[name]-[hash].js',
        assetFileNames: asset => (asset.names || [asset.name]).some(name => name?.endsWith('.css'))
          ? 'monaco.css' : 'assets/[name]-[hash][extname]'
      }
    }
  }
});
