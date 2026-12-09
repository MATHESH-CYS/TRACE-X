import { describe, expect, it, vi } from "vitest";
import api from "./api";
import { researchService } from "./researchService";

describe("Research Dataset & Benchmark API Client", () => {
  it("routes dataset, NLP evaluation, and anomaly experiment requests through /research/*", async () => {
    const getSpy = vi.spyOn(api, "get");
    const postSpy = vi.spyOn(api, "post");

    getSpy.mockResolvedValueOnce({ data: { items: [], total: 6, isolation_notice: "isolated" } });
    const catalog = await researchService.listDatasets();
    expect(getSpy).toHaveBeenCalledWith("/research/datasets");
    expect(catalog.total).toBe(6);

    postSpy.mockResolvedValueOnce({ data: { dataset_id: "loghub_openssh", records_saved: 4 } });
    const proc = await researchService.processDataset("loghub_openssh", {
      source_mode: "sample",
      limit: 100,
    });
    expect(postSpy).toHaveBeenCalledWith("/research/datasets/loghub_openssh/process", {
      source_mode: "sample",
      limit: 100,
    });
    expect(proc.records_saved).toBe(4);

    getSpy.mockResolvedValueOnce({ data: { default_model_id: "spacy_en_core_web_sm", models: [] } });
    const models = await researchService.listModels();
    expect(getSpy).toHaveBeenCalledWith("/research/models");
    expect(models.default_model_id).toBe("spacy_en_core_web_sm");

    postSpy.mockResolvedValueOnce({ data: { benchmarks: [] } });
    await researchService.evaluateNlp({
      model_id: "spacy_en_core_web_sm",
      include_deterministic: true,
    });
    expect(postSpy).toHaveBeenCalledWith("/research/evaluate-nlp", {
      model_id: "spacy_en_core_web_sm",
      include_deterministic: true,
    });

    postSpy.mockResolvedValueOnce({ data: { id: "exp-1", is_research_only: true } });
    const exp = await researchService.runIsolationForest({
      experiment_type: "paysim_transactions",
      contamination: 0.2,
    });
    expect(postSpy).toHaveBeenCalledWith("/research/experiments/isolation-forest", {
      experiment_type: "paysim_transactions",
      contamination: 0.2,
    });
    expect(exp.is_research_only).toBe(true);

    getSpy.mockRestore();
    postSpy.mockRestore();
  });
});
