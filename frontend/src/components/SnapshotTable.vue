<template>
  <el-table :data="rows" border stripe max-height="460">
    <el-table-column prop="label" label="字段" width="220" />
    <el-table-column prop="value" label="内容" min-width="320" show-overflow-tooltip />
  </el-table>
</template>

<script setup lang="ts">
import { computed } from "vue";

import { snapshotRows } from "../utils/snapshot";

const props = defineProps<{ snapshot?: string | null }>();

const rows = computed(() => snapshotRows(props.snapshot));
</script>
