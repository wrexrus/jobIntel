import { defineConfig } from "@playwright/test"

export default defineConfig({
  testDir: "./tests",
  workers: 2,
  use: { baseURL: "http://127.0.0.1:5174", channel: process.env.PW_CHANNEL || "msedge" },
  webServer: {
    command: "node node_modules/vite/bin/vite.js preview --host 127.0.0.1 --port 5174 --strictPort",
    url: "http://127.0.0.1:5174",
  },
})

