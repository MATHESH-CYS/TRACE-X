import api from "./api";

const FUTURE_MILESTONE_MSG =
  "Correlation, timeline, findings, and relationship graph endpoints are scheduled for Milestones 4-5.";

export const analysisService = {
  isAvailable: true,

  async runCaseAnalysis(caseId) {
    const { data } = await api.post(`/cases/${caseId}/analysis-runs`, null, {
      timeout: 60000,
    });
    return data;
  },

  async listCaseAnalysisRuns(caseId) {
    const { data } = await api.get(`/cases/${caseId}/analysis-runs`);
    return data;
  },

  async getAnalysisRun(analysisRunId) {
    const { data } = await api.get(`/analysis-runs/${analysisRunId}`);
    return data;
  },

  async getEntities(caseId, params = {}) {
    const query = {};
    if (params.entityType) query.entity_type = params.entityType;
    if (params.search && params.search.trim()) query.search = params.search.trim();
    if (params.analysisRunId) query.analysis_run_id = params.analysisRunId;
    const { data } = await api.get(`/cases/${caseId}/entities`, { params: query });
    return data;
  },

  async getEvidenceRecords(evidenceId, params = {}) {
    const query = {};
    if (params.analysisRunId) query.analysis_run_id = params.analysisRunId;
    const { data } = await api.get(`/evidence/${evidenceId}/records`, { params: query });
    return data;
  },

  async getCorrelations(caseId, params = {}) {
    const query = {};
    if (params.entityType) query.entity_type = params.entityType;
    if (params.sourceFile) query.source_file = params.sourceFile;
    if (params.search && params.search.trim()) query.search = params.search.trim();
    if (params.sortBy) query.sort_by = params.sortBy;
    if (params.sortOrder) query.sort_order = params.sortOrder;
    if (params.analysisRunId) query.analysis_run_id = params.analysisRunId;
    const { data } = await api.get(`/cases/${caseId}/correlations`, { params: query });
    return data;
  },

  async getCorrelationSummary(caseId, params = {}) {
    const query = {};
    if (params.entityType) query.entity_type = params.entityType;
    if (params.sourceFile) query.source_file = params.sourceFile;
    if (params.analysisRunId) query.analysis_run_id = params.analysisRunId;
    const { data } = await api.get(`/cases/${caseId}/correlations/summary`, { params: query });
    return data;
  },

  async getRelatedEntities(caseId, entityId, params = {}) {
    const query = {};
    if (params.entityType) query.entity_type = params.entityType;
    if (params.sourceFile) query.source_file = params.sourceFile;
    if (params.analysisRunId) query.analysis_run_id = params.analysisRunId;
    const { data } = await api.get(
      `/cases/${caseId}/entities/${entityId}/related`,
      { params: query }
    );
    return data;
  },

  async getTimeline(caseId, params = {}) {
    const query = {};
    if (params.startDate) query.start_date = params.startDate;
    if (params.endDate) query.end_date = params.endDate;
    if (params.eventType) query.event_type = params.eventType;
    if (params.sourceFile) query.source_file = params.sourceFile;
    if (params.entityId) query.entity_id = params.entityId;
    if (params.sortOrder) query.sort_order = params.sortOrder;
    if (params.includeUncomparable !== undefined) {
      query.include_uncomparable = params.includeUncomparable;
    }
    if (params.limit) query.limit = params.limit;
    if (params.offset !== undefined) query.offset = params.offset;
    if (params.analysisRunId) query.analysis_run_id = params.analysisRunId;
    const { data } = await api.get(`/cases/${caseId}/timeline`, { params: query });
    return data;
  },

  async getEvents(caseId, params = {}) {
    const query = {};
    if (params.timestampQuality) query.timestamp_quality = params.timestampQuality;
    if (params.startDate) query.start_date = params.startDate;
    if (params.endDate) query.end_date = params.endDate;
    if (params.eventType) query.event_type = params.eventType;
    if (params.sourceFile) query.source_file = params.sourceFile;
    if (params.entityId) query.entity_id = params.entityId;
    if (params.limit) query.limit = params.limit;
    if (params.offset !== undefined) query.offset = params.offset;
    const { data } = await api.get(`/cases/${caseId}/events`, { params: query });
    return data;
  },

  async getFindings(caseId, params = {}) {
    const query = {};
    if (params.severity) query.severity = params.severity;
    if (params.ruleId) query.rule_id = params.ruleId;
    if (params.reviewStatus) query.review_status = params.reviewStatus;
    if (params.search && params.search.trim()) query.search = params.search.trim();
    if (params.limit) query.limit = params.limit;
    if (params.offset !== undefined) query.offset = params.offset;
    if (params.analysisRunId) query.analysis_run_id = params.analysisRunId;
    const { data } = await api.get(`/cases/${caseId}/findings`, { params: query });
    return data;
  },

  async getFindingById(caseId, findingId) {
    const { data } = await api.get(`/cases/${caseId}/findings/${findingId}`);
    return data;
  },

  async getRelationshipGraph(caseId, params = {}) {
    const query = {};
    if (params.nodeTypes && params.nodeTypes.length > 0) {
      query.node_types = params.nodeTypes.join(",");
    }
    if (params.search && params.search.trim()) {
      query.search = params.search.trim();
    }
    if (params.maxNodes) {
      query.max_nodes = params.maxNodes;
    }
    if (params.analysisRunId) {
      query.analysis_run_id = params.analysisRunId;
    }
    const { data } = await api.get(`/cases/${caseId}/graph`, { params: query });
    return data;
  },
};
