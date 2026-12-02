import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 停录脚本通过 VITE_API_TARGET 指定后端地址；本地开发默认指向 12600。
// 容器部署时由 nginx 把 /api/ 代理到 api:12600，不走这里。
const apiTarget = process.env.VITE_API_TARGET || "http://127.0.0.1:12600";

export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    proxy: {
      "/api": {
        target: apiTarget,
        changeOrigin: true,
      },
    },
  },
  preview: {
    host: true,
    port: 4173,
    proxy: {
      "/api": {
        target: apiTarget,
        changeOrigin: true,
      },
    },
  },
});
