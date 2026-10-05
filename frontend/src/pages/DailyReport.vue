<template>
  <div>
    <div class="toolbar panel">
      <el-button type="primary" @click="generate">生成每日简报</el-button>
      <el-button @click="checkOllama">测试 Ollama 连接</el-button>
    </div>
    <div v-if="ollamaStatus" class="section panel">
      <el-table :data="statusRows" border stripe>
        <el-table-column prop="项目" label="项目" />
        <el-table-column prop="值" label="值" min-width="220" />
      </el-table>
    </div>
    <ErrorState
      v-if="loadError"
      class="section"
      title="简报加载失败"
      :message="loadError"
      :loading="loading"
      @retry="loadLatest"
    />
    <div v-else-if="report" class="section">
      <ReportCard :report="report" />
    </div>
    <EmptyState
      v-else
      class="section"
      description="暂无简报，点击上方按钮生成"
      action-text="生成每日简报"
      :loading="loading"
      @retry="generate"
    />
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from "element-plus";
import { computed, onMounted, ref } from "vue";

import { errorMessage, isNotFound } from "../api/client";
import { api } from "../api/fundpilot";
import { fieldLabel } from "../api/labels";
import type { Report } from "../api/types";
import EmptyState from "../components/EmptyState.vue";
import ErrorState from "../components/ErrorState.vue";
import ReportCard from "../components/ReportCard.vue";

const loading = ref(false);
const loadError = ref<string | null>(null);
const report = ref<Report | null>(null);
const ollamaStatus = ref<Record<string, unknown> | null>(null);
const statusRows = computed(() =>
  Object.entries(ollamaStatus.value || {}).map(([key, value]) => ({
    项目: fieldLabel(key),
    值: Array.isArray(value) ? value.join("、") : String(value),
  })),
);

async function loadLatest() {
  loading.value = true;
  loadError.value = null;
  try {
    report.value = await api.latestReport({ skipErrorToast: true });
  } catch (error) {
    if (isNotFound(error)) {
      report.value = null; // 尚未生成简报：正常空态
    } else {
      report.value = null;
      loadError.value = errorMessage(error);
    }
  } finally {
    loading.value = false;
  }
}

async function generate() {
  report.value = await api.generateDailyReport();
  ElMessage.success("已生成每日简报");
}

async function checkOllama() {
  ollamaStatus.value = (await api.ollamaStatus()) as Record<string, unknown>;
}

onMounted(loadLatest);
</script>
