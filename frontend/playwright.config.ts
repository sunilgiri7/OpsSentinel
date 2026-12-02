import {defineConfig} from "@playwright/test";

// E2E_BASE_URL targets an already-running stack (e.g. from a container); otherwise both servers start here.
const external = process.env.E2E_BASE_URL;

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  use: {
    baseURL: external ?? "http://localhost:3000", trace: "retain-on-failure",
    // Inside a container, map "localhost" to the Docker host so the app sees its trusted localhost origin.
    launchOptions: process.env.E2E_HOST_MAP ? {args: [`--host-resolver-rules=MAP localhost ${process.env.E2E_HOST_MAP}`]} : {},
  },
  projects: [
    {name: "desktop", use: {viewport: {width: 1440, height: 900}}},
    {name: "tablet", use: {viewport: {width: 768, height: 1024}}},
    {name: "mobile", use: {viewport: {width: 390, height: 844}}},
  ],
  webServer: external ? undefined : [
    {command: "python manage.py runserver 127.0.0.1:8000 --noreload", cwd: "..", url: "http://127.0.0.1:8000/api/v1/me", reuseExistingServer: true},
    {command: "npm run start", url: "http://localhost:3000", reuseExistingServer: true},
  ],
});
