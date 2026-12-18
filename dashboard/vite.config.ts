import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // The API allows CORS from this address only (CORS_ORIGINS).
  server: { port: 5173, strictPort: true },
});
