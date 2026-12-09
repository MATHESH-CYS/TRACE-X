import api from "./api";

function extractFilenameFromHeader(headerValue, fallbackName) {
  if (!headerValue) return fallbackName;
  const match = /filename="?([^";]+)"?/i.exec(headerValue);
  return match ? match[1] : fallbackName;
}

export const reportService = {
  isAvailable: true,

  async getReportOverview(caseId) {
    const { data } = await api.get(`/cases/${caseId}/report`);
    return data;
  },

  async getReportPreview(caseId, params = {}) {
    const query = {};
    if (params.analystNotes) query.analyst_notes = params.analystNotes;
    if (params.analysisRunId) query.analysis_run_id = params.analysisRunId;
    const { data } = await api.get(`/cases/${caseId}/report/preview`, {
      params: query,
    });
    return data;
  },

  async generateReportPdf(caseId, payload = {}) {
    const response = await api.post(`/cases/${caseId}/report/generate`, payload, {
      responseType: "blob",
      timeout: 60000,
    });
    const filename = extractFilenameFromHeader(
      response.headers?.["content-disposition"],
      `CyberTrace_Report_${caseId}.pdf`
    );
    return {
      blob: response.data,
      filename,
      reportId: response.headers?.["x-report-id"] || null,
      sha256: response.headers?.["x-report-sha256"] || null,
    };
  },

  async downloadLatestReportPdf(caseId) {
    const response = await api.get(`/cases/${caseId}/report`, {
      params: { download: true },
      responseType: "blob",
      timeout: 60000,
    });
    const filename = extractFilenameFromHeader(
      response.headers?.["content-disposition"],
      `CyberTrace_Report_${caseId}.pdf`
    );
    return {
      blob: response.data,
      filename,
      reportId: response.headers?.["x-report-id"] || null,
      sha256: response.headers?.["x-report-sha256"] || null,
    };
  },
};
