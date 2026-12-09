import api from "./api";

export const researchService = {
  async listDatasets() {
    const { data } = await api.get("/research/datasets");
    return data;
  },

  async processDataset(datasetId, payload = { source_mode: "sample", limit: 500 }) {
    const { data } = await api.post(`/research/datasets/${datasetId}/process`, payload);
    return data;
  },

  async listDatasetRecords(datasetId, params = {}) {
    const { data } = await api.get(`/research/datasets/${datasetId}/records`, {
      params,
    });
    return data;
  },

  async listModels() {
    const { data } = await api.get("/research/models");
    return data;
  },

  async evaluateNlp(payload = { model_id: "spacy_en_core_web_sm", include_deterministic: true }) {
    const { data } = await api.post("/research/evaluate-nlp", payload);
    return data;
  },

  async listBenchmarks(limit = 50) {
    const { data } = await api.get("/research/benchmarks", { params: { limit } });
    return data;
  },

  async runIsolationForest(
    payload = { experiment_type: "paysim_transactions", contamination: 0.2 }
  ) {
    const { data } = await api.post("/research/experiments/isolation-forest", payload);
    return data;
  },

  async listAnomalyExperiments(limit = 50) {
    const { data } = await api.get("/research/experiments", { params: { limit } });
    return data;
  },
};
