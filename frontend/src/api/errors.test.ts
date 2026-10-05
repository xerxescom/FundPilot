import { describe, expect, it } from "vitest";

import { errorMessage, isNotFound } from "./errors";

function axiosError(status: number, data: unknown, message = "Request failed") {
  return { isAxiosError: true, message, response: { status, data } };
}

describe("errorMessage", () => {
  it("提取 FastAPI detail 字符串", () => {
    expect(errorMessage(axiosError(400, { detail: "卖出份额超过可用持仓" }))).toBe("卖出份额超过可用持仓");
  });

  it("拼接 Pydantic 校验数组", () => {
    const error = axiosError(422, { detail: [{ msg: "字段必填" }, { msg: "数值无效" }] });
    expect(errorMessage(error)).toBe("字段必填；数值无效");
  });

  it("没有 detail 时回退到 axios 消息", () => {
    expect(errorMessage(axiosError(500, {}, "Network Error"))).toBe("Network Error");
  });

  it("处理非 axios 错误", () => {
    expect(errorMessage(new Error("自定义错误"))).toBe("自定义错误");
    expect(errorMessage("字符串错误")).toBe("请求失败");
    expect(errorMessage(undefined)).toBe("请求失败");
  });
});

describe("isNotFound", () => {
  it("只有 404 返回 true", () => {
    expect(isNotFound(axiosError(404, {}))).toBe(true);
    expect(isNotFound(axiosError(400, {}))).toBe(false);
    expect(isNotFound(new Error("x"))).toBe(false);
  });
});
