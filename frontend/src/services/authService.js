import api from "./api";

export const authService = {
  async register(payload) {
    const { data } = await api.post("/auth/register", payload);
    if (data?.access_token) {
      globalThis?.localStorage?.setItem("cybertrace_token", data.access_token);
    }
    return data;
  },

  async login(payload) {
    const { data } = await api.post("/auth/login", payload);
    if (data?.access_token) {
      globalThis?.localStorage?.setItem("cybertrace_token", data.access_token);
    }
    return data;
  },

  async me() {
    const { data } = await api.get("/auth/me");
    return data;
  },

  logout() {
    globalThis?.localStorage?.removeItem("cybertrace_token");
  },
};
