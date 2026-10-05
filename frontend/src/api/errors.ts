import axios from "axios";

/** 把 axios 错误统一转成可展示的中文提示（FastAPI 的 detail 可能是字符串或校验数组）。 */
export function errorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (Array.isArray(detail)) return detail.map((item) => item.msg).join("；");
    if (typeof detail === "string" && detail) return detail;
    return error.message || "请求失败";
  }
  return error instanceof Error ? error.message : "请求失败";
}

export function isNotFound(error: unknown): boolean {
  return axios.isAxiosError(error) && error.response?.status === 404;
}
