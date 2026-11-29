import {defineConfig} from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  use: {baseURL: "http://localhost:3000", trace: "retain-on-failure"},
  projects: [
    {name: "desktop", use: {viewport: {width: 1440, height: 900}}},
    {name: "tablet", use: {viewport: {width: 768, height: 1024}}},
    {name: "mobile", use: {viewport: {width: 390, height: 844}}},
  ],
  webServer: [
    {command: "python manage.py runserver 127.0.0.1:8000 --noreload", cwd: "..", url: "http://127.0.0.1:8000/api/v1/me"},
    {command: "npm run start", url: "http://localhost:3000"},
  ],
});
