import { describe, expect, it } from "vitest";

import { dateText, money, num, pct, scoreText } from "./format";

describe("pct", () => {
  it("百分比保留两位小数", () => {
    expect(pct(0.1234)).toBe("12.34%");
    expect(pct(-0.005)).toBe("-0.50%");
    expect(pct(0)).toBe("0.00%");
  });

  it("空值返回占位符", () => {
    expect(pct(null)).toBe("-");
    expect(pct(undefined)).toBe("-");
    expect(pct("")).toBe("-");
  });

  it("接受字符串数字", () => {
    expect(pct("0.5")).toBe("50.00%");
  });
});

describe("num / scoreText / money", () => {
  it("num 默认两位小数", () => {
    expect(num(1.234)).toBe("1.23");
    expect(num(null)).toBe("-");
  });

  it("money 带人民币符号", () => {
    expect(money(1234.5)).toBe("¥1234.50");
    expect(money(undefined)).toBe("-");
  });

  it("scoreText 处理空值", () => {
    expect(scoreText(72.456)).toBe("72.46");
    expect(scoreText(null)).toBe("-");
  });
});

describe("dateText", () => {
  it("截断到日期并处理空值", () => {
    expect(dateText("2026-05-01T12:00:00")).toBe("2026-05-01");
    expect(dateText(null)).toBe("暂无");
  });
});
