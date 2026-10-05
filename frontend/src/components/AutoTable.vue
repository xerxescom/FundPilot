<template>
  <el-table :data="rows" border stripe>
    <el-table-column
      v-for="column in columns"
      :key="column.key"
      :prop="column.key"
      :label="column.label || fieldLabel(column.key)"
      min-width="140"
      show-overflow-tooltip
    />
  </el-table>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { fieldLabel } from "../api/labels";

const props = withDefaults(
  defineProps<{
    rows: Array<Record<string, unknown>>;
    /** 显式列定义（键 + 可选中文表头）；不传时回退到首行字段（按字母序稳定输出） */
    columns?: Array<{ key: string; label?: string }>;
  }>(),
  { columns: undefined },
);

const columns = computed(() => {
  if (props.columns?.length) {
    return props.columns;
  }
  return Object.keys(props.rows[0] || {})
    .slice()
    .sort()
    .map((key) => ({ key, label: fieldLabel(key) }));
});
</script>
