import { defineStore } from "pinia";
import { ref, computed } from "vue";
import { login as apiLogin } from "../api/client";
import type { components } from "../types/api";

type LoginResponse = components["schemas"]["LoginResponse"];

export const useAuthStore = defineStore("auth", () => {
  const token = ref<string | null>(localStorage.getItem("access_token"));
  const expiresIn = ref<number | null>(null);
  const error = ref<string | null>(null);

  const isAuthenticated = computed(() => token.value !== null);

  async function loginAction(username: string, password: string) {
    error.value = null;
    try {
      const res: LoginResponse = await apiLogin({ username, password });
      token.value = res.access_token;
      expiresIn.value = res.expires_in;
      localStorage.setItem("access_token", res.access_token);
    } catch (e: unknown) {
      const detail = (e as { response?: { data?: { detail?: { error?: { message?: string } } } } })?.response?.data?.detail;
      error.value = detail?.error?.message ?? "登录失败";
      throw e;
    }
  }

  function logout() {
    token.value = null;
    expiresIn.value = null;
    error.value = null;
    localStorage.removeItem("access_token");
  }

  return { token, expiresIn, error, isAuthenticated, loginAction, logout };
});
