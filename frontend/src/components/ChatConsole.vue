<script setup lang="ts">
import { ref, nextTick, watch, onUnmounted, computed } from "vue";
import {
  createSession,
  exportReportDocx,
  fetchChatHistory,
  streamChat,
  summarizeReport,
} from "../api/client";
import type { components } from "../api/generated";

type ChatMessage = components["schemas"]["ChatMessage"];
type PaginationMeta = components["schemas"]["PaginationMeta"];
type ReportSummaryResponse = components["schemas"]["ReportSummaryResponse"];

interface LocalMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  streaming: boolean;
  fromHistory: boolean;
}

const props = defineProps<{ customerId: string }>();

const sessionId = ref<string | null>(null);
const messages = ref<LocalMessage[]>([]);
const input = ref("");
const sending = ref(false);
const sessionLoading = ref(false);
const listEl = ref<HTMLDivElement | null>(null);
const historyLoading = ref(false);
const historyMeta = ref<PaginationMeta | null>(null);
const reportLoading = ref(false);
const exporting = ref(false);
const reportError = ref("");
const currentReport = ref<ReportSummaryResponse | null>(null);

let _pending = "";
let _renderTimer: ReturnType<typeof setInterval> | null = null;

onUnmounted(() => {
  if (_renderTimer) clearInterval(_renderTimer);
});

function resetReport() {
  currentReport.value = null;
  reportError.value = "";
}

async function initSession() {
  sessionLoading.value = true;
  resetReport();
  try {
    const s = await createSession(props.customerId);
    sessionId.value = s.session_id;
  } finally {
    sessionLoading.value = false;
  }
}

async function loadHistory() {
  historyLoading.value = true;
  try {
    const res = await fetchChatHistory({
      customer_id: props.customerId,
      page: 1,
      page_size: 20,
    });
    historyMeta.value = res.meta;
    const historyMsgs: LocalMessage[] = (res.data ?? []).map(
      (m: ChatMessage) => ({
        id: m.id,
        role: m.role === "user" ? "user" : "assistant",
        content: m.content,
        streaming: false,
        fromHistory: true,
      }),
    );
    messages.value = [...historyMsgs, ...messages.value];
  } finally {
    historyLoading.value = false;
  }
}

async function loadMoreHistory() {
  if (!historyMeta.value) return;
  const nextPage = historyMeta.value.page + 1;
  const maxPage = Math.ceil(historyMeta.value.total / historyMeta.value.page_size);
  if (nextPage > maxPage) return;

  const res = await fetchChatHistory({
    customer_id: props.customerId,
    page: nextPage,
    page_size: historyMeta.value.page_size,
  });
  historyMeta.value = res.meta;
  const olderMsgs: LocalMessage[] = (res.data ?? []).map((m: ChatMessage) => ({
    id: m.id,
    role: m.role === "user" ? "user" : "assistant",
    content: m.content,
    streaming: false,
    fromHistory: true,
  }));
  messages.value = [...olderMsgs, ...messages.value];
}

const hasMoreHistory = computed(() => {
  if (!historyMeta.value) return false;
  return historyMeta.value.page * historyMeta.value.page_size < historyMeta.value.total;
});

async function generateReport() {
  if (!sessionId.value || reportLoading.value) return;
  reportLoading.value = true;
  reportError.value = "";
  try {
    currentReport.value = await summarizeReport(
      sessionId.value,
      "customer_service_summary",
    );
  } catch (e: unknown) {
    reportError.value = (e as Error).message || "报告生成失败";
  } finally {
    reportLoading.value = false;
  }
}

async function downloadReport() {
  if (!currentReport.value || exporting.value) return;
  exporting.value = true;
  reportError.value = "";
  try {
    await exportReportDocx(currentReport.value.report_id);
  } catch (e: unknown) {
    reportError.value = (e as Error).message || "报告下载失败";
  } finally {
    exporting.value = false;
  }
}

async function send() {
  const text = input.value.trim();
  if (!text || !sessionId.value || sending.value) return;
  input.value = "";
  sending.value = true;
  resetReport();

  const userMsg: LocalMessage = {
    id: "local_" + Date.now(),
    role: "user",
    content: text,
    streaming: false,
    fromHistory: false,
  };
  messages.value.push(userMsg);

  const localAiId = `local_ai_${Date.now()}`;
  const aiMsg: LocalMessage = {
    id: localAiId,
    role: "assistant",
    content: "",
    streaming: true,
    fromHistory: false,
  };
  messages.value.push(aiMsg);
  // 取回数组里被 Vue 响应式代理过的对象引用，后续都改它——
  // 直接改原始 aiMsg 的属性，Vue 追踪不到、界面不会重渲染（流式不显示的根因）
  const reactiveAiMsg = messages.value[messages.value.length - 1];
  await scrollToBottom();

  _pending = "";

  _renderTimer = setInterval(async () => {
    if (_pending.length > 0) {
      reactiveAiMsg.content += _pending;
      _pending = "";
      await scrollToBottom();
    }
  }, 50);

  try {
    for await (const event of streamChat(sessionId.value, text)) {
      if (event.type === "chunk") {
        _pending += event.content;
      } else if (event.type === "done") {
        reactiveAiMsg.streaming = false;
        if (_pending.length > 0) {
          reactiveAiMsg.content += _pending;
          _pending = "";
          await scrollToBottom();
        }
      }
    }
  } catch (e: unknown) {
    reactiveAiMsg.content = `[错误] ${(e as Error).message}`;
    reactiveAiMsg.streaming = false;
  } finally {
    if (_renderTimer) {
      clearInterval(_renderTimer);
      _renderTimer = null;
    }
    sending.value = false;
  }
}

async function scrollToBottom() {
  await nextTick();
  if (listEl.value) {
    listEl.value.scrollTop = listEl.value.scrollHeight;
  }
}

watch(() => props.customerId, () => {
  messages.value = [];
  historyMeta.value = null;
  resetReport();
  loadHistory();
  initSession();
}, { immediate: true });
</script>

<template>
  <div class="chat-console">
    <div class="chat-header">
      <div class="chat-title">
        <el-icon><ChatDotRound /></el-icon>
        <span>智能问答</span>
        <span class="session-id">{{ sessionId ? sessionId.slice(0, 14) : '连接中…' }}</span>
      </div>
      <div class="header-actions">
        <el-button
          size="small" text
          :disabled="!sessionId || sessionLoading || reportLoading"
          @click="generateReport"
        >
          <el-icon><Document /></el-icon>&nbsp;{{ reportLoading ? "生成中…" : "生成报告" }}
        </el-button>
        <el-button
          size="small" text
          :disabled="sessionLoading"
          @click="initSession"
        >
          <el-icon><Refresh /></el-icon>&nbsp;新会话
        </el-button>
      </div>
    </div>

    <div v-if="currentReport || reportError" class="report-panel">
      <el-alert v-if="reportError" :title="reportError" type="error" :closable="false" show-icon />
      <template v-if="currentReport">
        <div class="report-title">{{ currentReport.title }}</div>
        <p class="report-summary">{{ currentReport.summary }}</p>
        <ul class="report-actions-list">
          <li v-for="action in currentReport.key_actions" :key="action">
            {{ action }}
          </li>
        </ul>
        <el-button size="small" type="primary" plain :loading="exporting" @click="downloadReport">
          {{ exporting ? "下载中…" : "下载 Docx" }}
        </el-button>
      </template>
    </div>

    <div ref="listEl" class="chat-list">
      <div v-if="sessionLoading" class="chat-empty">创建会话中…</div>

      <div v-if="hasMoreHistory && !historyLoading" class="load-more-bar">
        <el-button size="small" text type="primary" @click="loadMoreHistory">加载更早的记录</el-button>
      </div>
      <div v-if="historyLoading" class="chat-empty">加载历史记录中…</div>

      <div
        v-if="!sessionLoading && !historyLoading && messages.length === 0"
        class="chat-welcome"
      >
        <div class="welcome-icon"><el-icon :size="40"><MagicStick /></el-icon></div>
        <p class="welcome-title">政务数据资源目录智能问答</p>
        <p class="welcome-sub">上传数据资源目录文档后，向我提问即可检索答案</p>
      </div>

      <div
        v-for="msg in messages"
        :key="msg.id"
        :class="[
          'chat-msg',
          msg.role === 'user' ? 'msg-user' : 'msg-bot',
          { 'msg-history': msg.fromHistory },
        ]"
      >
        <div v-if="msg.role !== 'user'" class="msg-avatar bot">
          <el-icon><Service /></el-icon>
        </div>
        <div class="msg-body">
          <div class="msg-role">
            <template v-if="msg.fromHistory">历史消息</template>
            <template v-else>{{ msg.role === "user" ? "我" : "AI 助手" }}</template>
          </div>
          <div class="msg-text">
            {{ msg.content }}
            <span v-if="msg.streaming" class="cursor-blink">▋</span>
          </div>
        </div>
        <div v-if="msg.role === 'user'" class="msg-avatar user">
          <el-icon><UserFilled /></el-icon>
        </div>
      </div>
    </div>

    <div class="chat-input-bar">
      <el-input
        v-model="input"
        type="text"
        size="large"
        placeholder="输入你的问题，按 Enter 发送…"
        :disabled="sending || !sessionId"
        @keydown.enter="send"
      />
      <el-button
        type="primary"
        size="large"
        :icon="'Promotion'"
        :loading="sending"
        :disabled="sending || !sessionId || !input.trim()"
        @click="send"
      >发送</el-button>
    </div>
  </div>
</template>

<style scoped>
.chat-console {
  display: flex;
  flex-direction: column;
  height: calc(100vh - 140px);
  min-height: 520px;
  border-radius: 10px;
  overflow: hidden;
  background: #fff;
  box-shadow: 0 1px 3px rgba(0,0,0,.06);
}

.chat-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 18px;
  border-bottom: 1px solid #eef1f6;
  background: #fff;
}
.chat-title {
  display: flex; align-items: center; gap: 7px;
  font-size: 1rem; font-weight: 600; color: #1d2129;
}
.chat-title .el-icon { color: #1a5fb4; }
.session-id {
  font-size: .72rem; color: #a8afba; font-weight: 400;
  background: #f2f4f8; padding: 2px 8px; border-radius: 4px; margin-left: 4px;
}
.header-actions { display: flex; gap: 4px; }

.report-panel {
  padding: 14px 18px;
  border-bottom: 1px solid #eef1f6;
  background: #f9fbff;
  font-size: .85rem;
}
.report-title { font-weight: 700; color: #1d2129; margin-bottom: 6px; }
.report-summary { margin: 0 0 8px; color: #4e5969; line-height: 1.6; }
.report-actions-list { margin: 0 0 12px 18px; color: #4e5969; }

.chat-list {
  flex: 1;
  overflow-y: auto;
  padding: 20px 18px;
  background: #f7f9fc;
}

.chat-empty { text-align: center; color: #a8afba; padding-top: 40px; font-size: .88rem; }

.chat-welcome {
  text-align: center;
  padding-top: 60px;
  color: #86909c;
}
.welcome-icon {
  width: 76px; height: 76px; margin: 0 auto 16px;
  border-radius: 50%;
  background: linear-gradient(135deg, #e8f1fb, #d6e8fa);
  color: #1a5fb4;
  display: flex; align-items: center; justify-content: center;
}
.welcome-title { font-size: 1.05rem; font-weight: 600; color: #4e5969; margin-bottom: 6px; }
.welcome-sub { font-size: .84rem; color: #a8afba; }

.load-more-bar { text-align: center; margin-bottom: 12px; }

.chat-msg {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin-bottom: 18px;
  max-width: 88%;
}
.msg-user { margin-left: auto; flex-direction: row; justify-content: flex-end; }
.msg-bot  { margin-right: auto; }
.msg-history { opacity: .72; }

.msg-avatar {
  flex-shrink: 0;
  width: 34px; height: 34px; border-radius: 9px;
  display: flex; align-items: center; justify-content: center;
  color: #fff;
}
.msg-avatar.bot  { background: linear-gradient(135deg, #1a5fb4, #2c7be5); }
.msg-avatar.user { background: #86909c; }

.msg-body { min-width: 0; }
.msg-role { font-size: .72rem; color: #a8afba; margin-bottom: 4px; }
.msg-user .msg-body { text-align: right; }

.msg-text {
  display: inline-block;
  padding: 10px 14px;
  border-radius: 12px;
  font-size: .92rem;
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
  text-align: left;
}
.msg-bot  .msg-text {
  background: #fff; color: #1d2129;
  border: 1px solid #eef1f6;
  border-top-left-radius: 4px;
}
.msg-user .msg-text {
  background: #1a5fb4; color: #fff;
  border-top-right-radius: 4px;
}

.cursor-blink {
  animation: blink 1s step-end infinite;
  color: #1a5fb4;
  font-weight: 700;
}
@keyframes blink { 0%, 100% { opacity: 1; } 50% { opacity: 0; } }

.chat-input-bar {
  display: flex;
  gap: 10px;
  padding: 14px 18px;
  border-top: 1px solid #eef1f6;
  background: #fff;
}
.chat-input-bar .el-input { flex: 1; }
</style>
