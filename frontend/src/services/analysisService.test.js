import { describe, expect, it, vi } from "vitest";
import api from "./api";
import { analysisService } from "./analysisService";

describe("Analysis & Entity Extraction Service", () => {
  it("triggers analysis runs, fetches entities, and retrieves source records", async () => {
    const postSpy = vi.spyOn(api, "post").mockResolvedValueOnce({
      data: {
        id: "run-1",
        case_id: "case-1",
        status: "completed",
        processed_files: 4,
      },
    });
    const getSpy = vi.spyOn(api, "get");

    const run = await analysisService.runCaseAnalysis("case-1");
    expect(postSpy).toHaveBeenCalledWith(
      "/cases/case-1/analysis-runs",
      null,
      { timeout: 60000 }
    );
    expect(run.processed_files).toBe(4);

    getSpy.mockResolvedValueOnce({ data: { items: [run], total: 1 } });
    await analysisService.listCaseAnalysisRuns("case-1");
    expect(getSpy).toHaveBeenCalledWith("/cases/case-1/analysis-runs");

    getSpy.mockResolvedValueOnce({ data: { items: [], total: 0 } });
    await analysisService.getEntities("case-1", {
      entityType: "IP",
      search: "198.51",
    });
    expect(getSpy).toHaveBeenCalledWith("/cases/case-1/entities", {
      params: { entity_type: "IP", search: "198.51" },
    });

    getSpy.mockResolvedValueOnce({ data: { items: [], total: 0 } });
    await analysisService.getEvidenceRecords("ev-1", { analysisRunId: "run-1" });
    expect(getSpy).toHaveBeenCalledWith("/evidence/ev-1/records", {
      params: { analysis_run_id: "run-1" },
    });

    getSpy.mockResolvedValueOnce({ data: { items: [], total: 0 } });
    await analysisService.getCorrelations("case-1", {
      entityType: "EMAIL",
      sourceFile: "server.log",
      sortBy: "source_file_count",
      sortOrder: "desc",
    });
    expect(getSpy).toHaveBeenCalledWith("/cases/case-1/correlations", {
      params: {
        entity_type: "EMAIL",
        source_file: "server.log",
        sort_by: "source_file_count",
        sort_order: "desc",
      },
    });

    getSpy.mockResolvedValueOnce({ data: { total_correlated_entities: 2 } });
    const summary = await analysisService.getCorrelationSummary("case-1");
    expect(getSpy).toHaveBeenCalledWith("/cases/case-1/correlations/summary", {
      params: {},
    });
    expect(summary.total_correlated_entities).toBe(2);

    getSpy.mockResolvedValueOnce({ data: { entity_id: "ent-1", related_entities: [] } });
    await analysisService.getRelatedEntities("case-1", "ent-1");
    expect(getSpy).toHaveBeenCalledWith("/cases/case-1/entities/ent-1/related", {
      params: {},
    });

    getSpy.mockResolvedValueOnce({ data: { items: [], comparable_count: 3 } });
    const tl = await analysisService.getTimeline("case-1", {
      eventType: "AUTH_FAILED",
      sortOrder: "asc",
    });
    expect(getSpy).toHaveBeenCalledWith("/cases/case-1/timeline", {
      params: { event_type: "AUTH_FAILED", sort_order: "asc" },
    });
    expect(tl.comparable_count).toBe(3);

    getSpy.mockResolvedValueOnce({ data: { items: [], total: 0 } });
    await analysisService.getEvents("case-1", { timestampQuality: "MISSING" });
    expect(getSpy).toHaveBeenCalledWith("/cases/case-1/events", {
      params: { timestamp_quality: "MISSING" },
    });

    getSpy.mockResolvedValueOnce({
      data: { items: [], total: 1, risk_score_summary: { total_score: 30 } },
    });
    const findings = await analysisService.getFindings("case-1", {
      severity: "HIGH",
      ruleId: "R001",
    });
    expect(getSpy).toHaveBeenCalledWith("/cases/case-1/findings", {
      params: { severity: "HIGH", rule_id: "R001" },
    });
    expect(findings.risk_score_summary.total_score).toBe(30);

    getSpy.mockResolvedValueOnce({ data: { finding_id: "f-1" } });
    await analysisService.getFindingById("case-1", "f-1");
    expect(getSpy).toHaveBeenCalledWith("/cases/case-1/findings/f-1");

    getSpy.mockResolvedValueOnce({ data: { nodes: [], edges: [] } });
    await analysisService.getRelationshipGraph("case-1", {
      nodeTypes: ["IP", "EMAIL"],
      maxNodes: 100,
    });
    expect(getSpy).toHaveBeenCalledWith("/cases/case-1/graph", {
      params: { node_types: "IP,EMAIL", max_nodes: 100 },
    });

    postSpy.mockRestore();
    getSpy.mockRestore();
  });
});
