<script setup lang="ts">
import { ref } from "vue";
import { useAuthStore } from "./stores/auth";
import ChatConsole from "./components/ChatConsole.vue";
import KnowledgeUpload from "./components/KnowledgeUpload.vue";

const auth = useAuthStore();

// ── 登录表单（演示预设值）─────────────────────────────────────
const username = ref("admin@example.com");
const password = ref("admin123");
const loginLoading = ref(false);

async function handleLogin() {
  loginLoading.value = true;
  try {
    await auth.loginAction(username.value, password.value);
  } finally {
    loginLoading.value = false;
  }
}

// 当前会话客户标识（多租户/多会话演示用）
const customerId = ref("cust_001");
</script>

<template>
  <!-- ═══════════ 未登录：品牌化登录页 ═══════════ -->
  <div v-if="!auth.isAuthenticated" class="login-page">
    <div class="login-card">
      <div class="login-brand">
        <div class="brand-logo">
          <el-icon :size="28"><DataAnalysis /></el-icon>
        </div>
        <h1>政务数据资源目录<br />智能问答助手</h1>
        <p class="login-sub">RAG + LangGraph Agent · 数据资源检索与问答</p>
      </div>

      <el-form class="login-form" @submit.prevent="handleLogin">
        <el-input
          v-model="username"
          size="large"
          placeholder="账号"
          :prefix-icon="'User'"
        />
        <el-input
          v-model="password"
          type="password"
          size="large"
          placeholder="密码"
          show-password
          :prefix-icon="'Lock'"
          @keyup.enter="handleLogin"
        />
        <el-button
          type="primary"
          size="large"
          class="login-btn"
          :loading="loginLoading"
          @click="handleLogin"
        >
          {{ loginLoading ? "登录中..." : "登 录" }}
        </el-button>
        <el-alert
          v-if="auth.error"
          :title="auth.error"
          type="error"
          :closable="false"
          show-icon
        />
      </el-form>
      <p class="login-tip">演示账号已预填，直接点击登录即可体验</p>
    </div>
  </div>

  <!-- ═══════════ 已登录：应用主界面 ═══════════ -->
  <div v-else class="app-shell">
    <!-- 顶部品牌栏 -->
    <header class="app-header">
      <div class="header-left">
        <div class="brand-logo sm">
          <el-icon :size="20"><DataAnalysis /></el-icon>
        </div>
        <div class="header-title">
          <span class="title-main">政务数据资源目录智能问答助手</span>
          <span class="title-tag">试点 · POC</span>
        </div>
      </div>
      <div class="header-right">
        <el-tag type="success" size="small" effect="plain">已连接</el-tag>
        <el-button text @click="auth.logout()">
          <el-icon><SwitchButton /></el-icon>&nbsp;退出
        </el-button>
      </div>
    </header>

    <!-- 左右双栏主体 -->
    <main class="app-main">
      <!-- 左栏：知识库管理 -->
      <aside class="app-side">
        <KnowledgeUpload />
        <div class="side-tips">
          <h4><el-icon><InfoFilled /></el-icon> 试试这样问</h4>
          <ul>
            <li>有没有企业注册相关的数据？</li>
            <li>社保数据谁提供的，怎么申请？</li>
            <li>哪些数据是无条件开放的？</li>
          </ul>
        </div>
      </aside>

      <!-- 右栏：智能问答 -->
      <section class="app-content">
        <ChatConsole :customer-id="customerId" />
      </section>
    </main>
  </div>
</template>

<style>
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  font-family: "PingFang SC", "Microsoft YaHei", system-ui, -apple-system, sans-serif;
  background: #eef1f6;
  color: #1d2129;
}

/* 政务蓝主色调 */
:root {
  --gov-blue: #1a5fb4;
  --gov-blue-dark: #164e94;
  --gov-blue-light: #e8f1fb;
}

/* ────────── 登录页 ────────── */
.login-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #1a5fb4 0%, #2c7be5 60%, #4a9de8 100%);
  padding: 20px;
}
.login-card {
  width: 100%;
  max-width: 400px;
  background: #fff;
  border-radius: 16px;
  padding: 40px 36px;
  box-shadow: 0 20px 60px rgba(20, 78, 148, .25);
}
.login-brand { text-align: center; margin-bottom: 28px; }
.brand-logo {
  width: 60px; height: 60px;
  margin: 0 auto 16px;
  border-radius: 14px;
  background: linear-gradient(135deg, #1a5fb4, #2c7be5);
  color: #fff;
  display: flex; align-items: center; justify-content: center;
}
.brand-logo.sm { width: 36px; height: 36px; border-radius: 9px; margin: 0; }
.login-brand h1 { font-size: 1.35rem; line-height: 1.4; color: #1d2129; }
.login-sub { margin-top: 10px; font-size: .82rem; color: #86909c; }
.login-form { display: flex; flex-direction: column; gap: 16px; }
.login-btn { width: 100%; margin-top: 4px; font-size: 1rem; letter-spacing: 4px; }
.login-tip { margin-top: 18px; text-align: center; font-size: .78rem; color: #a8afba; }

/* ────────── 应用外壳 ────────── */
.app-shell { min-height: 100vh; display: flex; flex-direction: column; }
.app-header {
  height: 60px;
  background: #fff;
  border-bottom: 1px solid #e5e8ef;
  display: flex; align-items: center; justify-content: space-between;
  padding: 0 24px;
  box-shadow: 0 1px 4px rgba(0,0,0,.04);
  position: sticky; top: 0; z-index: 10;
}
.header-left { display: flex; align-items: center; gap: 12px; }
.header-title { display: flex; align-items: center; gap: 10px; }
.title-main { font-size: 1.05rem; font-weight: 600; color: #1d2129; }
.title-tag {
  font-size: .7rem; color: var(--gov-blue);
  background: var(--gov-blue-light);
  padding: 2px 8px; border-radius: 4px;
}
.header-right { display: flex; align-items: center; gap: 12px; }

.app-main {
  flex: 1;
  display: grid;
  grid-template-columns: 340px 1fr;
  gap: 20px;
  max-width: 1280px;
  width: 100%;
  margin: 0 auto;
  padding: 20px 24px;
}
.app-side { display: flex; flex-direction: column; gap: 16px; }
.app-content { min-width: 0; }

.side-tips {
  background: #fff;
  border-radius: 10px;
  padding: 16px 18px;
  box-shadow: 0 1px 3px rgba(0,0,0,.06);
}
.side-tips h4 {
  font-size: .9rem; color: #1d2129; margin-bottom: 10px;
  display: flex; align-items: center; gap: 6px;
}
.side-tips h4 .el-icon { color: var(--gov-blue); }
.side-tips ul { list-style: none; }
.side-tips li {
  font-size: .82rem; color: #4e5969;
  padding: 7px 12px; margin-bottom: 6px;
  background: #f7f9fc; border-radius: 6px;
  border-left: 3px solid var(--gov-blue-light);
}

/* 响应式：窄屏改单列 */
@media (max-width: 880px) {
  .app-main { grid-template-columns: 1fr; }
  .title-main { font-size: .9rem; }
}

/* Element Plus 主色覆盖为政务蓝 */
.el-button--primary {
  --el-button-bg-color: var(--gov-blue);
  --el-button-border-color: var(--gov-blue);
  --el-button-hover-bg-color: var(--gov-blue-dark);
  --el-button-hover-border-color: var(--gov-blue-dark);
}
</style>
