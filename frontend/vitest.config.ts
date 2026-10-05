import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    // 只跑 src 下的单元测试；e2e/*.spec.ts 由 Playwright 运行
    include: ["src/**/*.test.ts"],
    environment: "node",
  },
});
