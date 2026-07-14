<script setup lang="ts">
import { onUnmounted, ref } from "vue";
import { fetchKnowledgeTaskStatus, uploadKnowledge } from "../api/client";
import type { components } from "../api/generated";

type KnowledgeTaskStatusResponse = components["schemas"]["KnowledgeTaskStatusResponse"];

const selectedFile = ref<File | null>(null);
const fileInput = ref<HTMLInputElement | null>(null);
const uploading = ref(false);
const polling = ref(false);
const error = ref("");
const taskStatus = ref<KnowledgeTaskStatusResponse | null>(null);

let pollTimer: ReturnType<typeof setTimeout> | null = null;
let pollCount = 0;

onUnmounted(() => {
  if (pollTimer) clearTimeout(pollTimer);
});

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement;
  selectedFile.value = input.files?.[0] ?? null;
  taskStatus.value = null;
  error.value = "";
  stopPolling();
}

function stopPolling() {
  polling.value = false;
  pollCount = 0;
  if (pollTimer) {
    clearTimeout(pollTimer);
    pollTimer = null;
  }
}

async function upload() {
  if (!selectedFile.value || uploading.value) return;
  uploading.value = true;
  error.value = "";
  taskStatus.value = null;
  stopPolling();
  try {
    const result = await uploadKnowledge(selectedFile.value);
    taskStatus.value = {
      task_id: result.task_id,
      status: "processing",
      chunk_count: 0,
      error: "",
    };
    startPolling(result.task_id);
  } catch (e: unknown) {
    error.value = (e as Error).message || "上传失败";
  } finally {
    uploading.value = false;
  }
}

function startPolling(taskId: string) {
  polling.value = true;
  pollCount = 0;
  void pollStatus(taskId);
}

async function pollStatus(taskId: string) {
  try {
    const status = await fetchKnowledgeTaskStatus(taskId);
    taskStatus.value = status;
    if (status.status !== "processing" || pollCount >= 10) {
      stopPolling();
      return;
    }
    pollCount += 1;
    pollTimer = setTimeout(() => void pollStatus(taskId), 1000);
  } catch (e: unknown) {
    stopPolling();
    error.value = (e as Error).message || "任务状态查询失败";
  }
}
</script>

<template>
  <div class="knowledge-card">
    <div class="card-title">
      <el-icon><FolderOpened /></el-icon>
      <span>知识库管理</span>
    </div>
    <p class="card-desc">上传数据资源目录文档（Markdown / TXT / PDF / Docx），系统将异步解析、分块并向量化入库。</p>

    <div class="upload-box">
      <input
        ref="fileInput"
        type="file"
        accept=".md,.txt,.pdf,.docx"
        :disabled="uploading"
        style="display:none"
        @change="onFileChange"
      />
      <el-button
        :icon="'Upload'"
        @click="() => fileInput?.click()"
        :disabled="uploading"
      >选择文件</el-button>
      <el-button
        type="primary"
        :icon="'Position'"
        :loading="uploading"
        :disabled="!selectedFile || uploading"
        @click="upload"
      >{{ uploading ? "上传中" : "上传入库" }}</el-button>
    </div>

    <div v-if="selectedFile" class="file-info">
      <el-icon><Document /></el-icon>
      {{ selectedFile.name }}
      <span class="file-size">{{ Math.ceil(selectedFile.size / 1024) }} KB</span>
    </div>

    <div v-if="taskStatus" class="upload-result">
      <div class="result-row">
        <span class="result-label">处理状态</span>
        <el-tag
          :type="taskStatus.status === 'completed' ? 'success'
            : taskStatus.status === 'failed' ? 'danger' : 'warning'"
          size="small"
          effect="light"
        >
          {{ taskStatus.status === 'completed' ? '已完成'
            : taskStatus.status === 'failed' ? '失败'
            : (polling ? '处理中…' : '处理中') }}
        </el-tag>
      </div>
      <div class="result-row">
        <span class="result-label">切片数</span>
        <span class="result-val">{{ taskStatus.chunk_count }}</span>
      </div>
      <div v-if="taskStatus.error" class="result-row">
        <span class="result-label">错误</span>
        <span class="result-val err">{{ taskStatus.error }}</span>
      </div>
      <p class="result-hint">切片已通过 bge-m3 向量化并写入 Chroma 向量库</p>
    </div>

    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon class="mt" />
  </div>
</template>

<style scoped>
.knowledge-card {
  background: #fff;
  border-radius: 10px;
  padding: 18px 20px;
  box-shadow: 0 1px 3px rgba(0,0,0,.06);
}
.card-title {
  display: flex; align-items: center; gap: 7px;
  font-size: 1rem; font-weight: 600; color: #1d2129;
}
.card-title .el-icon { color: #1a5fb4; }
.card-desc {
  margin: 8px 0 14px;
  font-size: .8rem; line-height: 1.6; color: #86909c;
}
.upload-box { display: flex; gap: 10px; }
.file-info {
  display: flex; align-items: center; gap: 6px;
  margin-top: 12px; padding: 8px 12px;
  background: #f7f9fc; border-radius: 6px;
  font-size: .82rem; color: #4e5969;
}
.file-info .el-icon { color: #1a5fb4; }
.file-size { color: #a8afba; margin-left: auto; }

.upload-result {
  margin-top: 14px; padding: 12px 14px;
  border-radius: 8px;
  background: #f0f7ff;
  border: 1px solid #d8ebff;
}
.result-row {
  display: flex; align-items: center; justify-content: space-between;
  padding: 4px 0; font-size: .84rem;
}
.result-label { color: #86909c; }
.result-val { font-weight: 600; color: #1d2129; }
.result-val.err { color: #f56c6c; font-weight: 400; }
.result-hint {
  margin-top: 8px; padding-top: 8px;
  border-top: 1px dashed #d8ebff;
  font-size: .75rem; color: #86909c;
}
.mt { margin-top: 12px; }
</style>

