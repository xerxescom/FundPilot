<template>
  <div v-loading="loading">
    <div class="toolbar panel">
      <el-select v-model="selectedId" placeholder="选择日报" style="min-width: 420px" :disabled="!reports.length">
        <el-option
          v-for="item in reports"
          :key="item.id"
          :label="`${item.id} - ${item.created_at.slice(0, 16)} - ${item.model_name}`"
          :value="item.id"
        />
      </el-select>
    </div>
    <ErrorState v-if="loadError" title="历史日报加载失败" :message="loadError" :loading="loading" @retry="load" />
    <EmptyState
      v-else-if="!loading && !reports.length"
      description="暂无历史日报，先在每日简报页生成"
      action-text="重新加载"
      :loading="loading"
      @retry="load"
    />
    <template v-else>
      <ReportCard v-if="selectedReport" class="section" :report="selectedReport" />
      <div v-if="selectedReport?.input_snapshot" class="section panel">
        <h2 class="section-title">输入数据摘要</h2>
        <SnapshotTable :snapshot="selectedReport.input_snapshot" />
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";

import { errorMessage } from "../api/client";
import { api } from "../api/fundpilot";
import type { Report } from "../api/types";
import EmptyState from "../components/EmptyState.vue";
import ErrorState from "../components/ErrorState.vue";
import ReportCard from "../components/ReportCard.vue";
import SnapshotTable from "../components/SnapshotTable.vue";

const loading = ref(false);
const loadError = ref<string | null>(null);
const reports = ref<Report[]>([]);
const selectedId = ref<number>();
const selectedReport = computed(() => reports.value.find((item) => item.id === selectedId.value));

async function load() {
  loading.value = true;
  loadError.value = null;
  try {
    reports.value = await api.reportHistory(50, { skipErrorToast: true });
    selectedId.value = reports.value[0]?.id;
  } catch (error) {
    reports.value = [];
    loadError.value = errorMessage(error);
  } finally {
    loading.value = false;
  }
}

onMounted(load);
</script>
