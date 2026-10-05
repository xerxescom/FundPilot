import { describe, expect, it } from "vitest";

import { snapshotRows } from "./snapshot";

describe("snapshotRows", () => {
  it("把 JSON 快照摊平成键值行", () => {
    const rows = snapshotRows(JSON.stringify({ watchlist_count: 12, market: "偏强" }));
    expect(rows).toHaveLength(2);
    expect(rows[0].value).toBe("12");
    expect(rows[1].value).toBe("偏强");
  });

  it("数组与对象压成一行文本", () => {
    const rows = snapshotRows(JSON.stringify({ issues: ["缺行情", "断档"], detail: { a: 1, b: 2 } }));
    expect(rows[0].value).toBe("缺行情、断档");
    // 未知字段名走 fieldLabel 的 "key (key)" 回退
    expect(rows[1].value).toBe("a (a): 1；b (b): 2");
  });

  it("空值输出占位符", () => {
    const rows = snapshotRows(JSON.stringify({ missing: null }));
    expect(rows[0].value).toBe("—");
  });

  it("解析失败时回退原文", () => {
    const rows = snapshotRows("不是 JSON 的文本");
    expect(rows[0].label).toBe("原始内容");
    expect(rows[0].value).toContain("不是 JSON");
  });

  it("空输入返回空数组", () => {
    expect(snapshotRows(null)).toEqual([]);
    expect(snapshotRows("")).toEqual([]);
  });
});
