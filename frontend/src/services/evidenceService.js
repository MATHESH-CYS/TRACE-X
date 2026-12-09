import api from "./api";

export const evidenceService = {
  isAvailable: true,

  async uploadEvidence(caseId, files, onUploadProgress) {
    const formData = new FormData();
    files.forEach((file) => {
      formData.append("files", file);
    });

    const { data } = await api.post(`/cases/${caseId}/evidence`, formData, {
      headers: {
        "Content-Type": undefined,
      },
      timeout: 60000,
      onUploadProgress: (progressEvent) => {
        if (!onUploadProgress || !progressEvent.total) return;
        const percent = Math.round((progressEvent.loaded * 100) / progressEvent.total);
        onUploadProgress(Math.min(100, Math.max(0, percent)));
      },
    });
    return data;
  },

  async listCaseEvidence(caseId, params = {}) {
    const query = {};
    if (params.fileType) {
      query.file_type = params.fileType;
    }
    const { data } = await api.get(`/cases/${caseId}/evidence`, { params: query });
    return data;
  },

  async getEvidenceById(evidenceId) {
    const { data } = await api.get(`/evidence/${evidenceId}`);
    return data;
  },

  async verifyIntegrity(evidenceId) {
    const { data } = await api.get(`/evidence/${evidenceId}/integrity`);
    return data;
  },
};
