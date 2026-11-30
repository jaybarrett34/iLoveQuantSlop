import { defineConfig } from "vite";

// Renderer build. Electron loads dist/index.html from disk, so asset paths are relative.
export default defineConfig({
  root: ".",
  base: "./",
  publicDir: "public",
  build: {
    outDir: "dist",
    emptyOutDir: true,
    target: "chrome130",
    sourcemap: true,
    chunkSizeWarningLimit: 1200,
  },
  server: { port: 5173, strictPort: true, host: "127.0.0.1" },
});
