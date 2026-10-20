import { defineConfig } from "astro/config";

// 部署在 GitHub Pages：https://iflin.github.io/abec/
export default defineConfig({
  site: "https://iflin.github.io",
  base: "/abec",
  trailingSlash: "always",
  build: { format: "directory" },
});
