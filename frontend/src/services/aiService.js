import api from "./api";

export const aiService = {
  async checkAiHealth() {
    const { data } = await api.get("/ai/health");
    return data;
  },

  async analyzeCase(caseId, payload = { task_type: "evidence_summarization" }) {
    const { data } = await api.post(`/cases/${caseId}/ai-analyze`, payload, {
      timeout: 60000,
    });
    return data;
  },

  async listCaseAnalyses(caseId) {
    const { data } = await api.get(`/cases/${caseId}/ai-analyses`);
    return data;
  },
};
