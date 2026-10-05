import { fieldLabel } from "../api/labels";

export interface SnapshotRow {
  label: string;
  value: string;
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (Array.isArray(value)) return value.length ? value.map(formatValue).join("、") : "（空）";
  if (typeof value === "object") {
    const parts = Object.entries(value as Record<string, unknown>)
      .slice(0, 8)
      .map(([key, item]) => `${fieldLabel(key)}: ${formatValue(item)}`);
    const text = parts.join("；");
    return text.length > 160 ? `${text.slice(0, 160)}…` : text;
  }
  const text = String(value);
  return text.length > 160 ? `${text.slice(0, 160)}…` : text;
}

/** 把报告输入快照（JSON 字符串）摊平成可读的键值行；解析失败时原样返回。 */
export function snapshotRows(snapshot: string | null | undefined): SnapshotRow[] {
  if (!snapshot) return [];
  let parsed: unknown;
  try {
    parsed = JSON.parse(snapshot);
  } catch {
    return [{ label: "原始内容", value: String(snapshot).slice(0, 2000) }];
  }
  if (parsed === null || typeof parsed !== "object") {
    return [{ label: "内容", value: formatValue(parsed) }];
  }
  return Object.entries(parsed as Record<string, unknown>).map(([key, value]) => ({
    label: fieldLabel(key),
    value: formatValue(value),
  }));
}
