import api from "./api";

export const caseService = {
  async checkHealth() {
    const { data } = await api.get("/health");
    return data;
  },

  async listCases(params = {}) {
    const cleanParams = {};
    if (params.status) cleanParams.status = params.status;
    if (params.search && params.search.trim()) cleanParams.search = params.search.trim();
    const { data } = await api.get("/cases", { params: cleanParams });
    return data;
  },

  async createCase(payload) {
    const { data } = await api.post("/cases", payload);
    return data;
  },

  async getCaseById(caseId) {
    const { data } = await api.get(`/cases/${caseId}`);
    return data;
  },
};
