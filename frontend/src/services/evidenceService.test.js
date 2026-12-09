import { describe, expect, it, vi } from "vitest";
import api from "./api";
import { evidenceService } from "./evidenceService";

describe("Evidence Service Integration", () => {
  it("uploads multiple files using FormData and centralized Axios client", async () => {
    const postSpy = vi.spyOn(api, "post").mockResolvedValueOnce({
      data: {
        case_id: "550e8400-e29b-41d4-a716-446655440000",
        total_files: 2,
        uploaded_count: 2,
        failed_count: 0,
        results: [],
      },
    });

    const f1 = new File(["log line"], "auth.log", { type: "text/plain" });
    const f2 = new File(['{"ok":true}'], "alert.json", { type: "application/json" });
    const result = await evidenceService.uploadEvidence(
      "550e8400-e29b-41d4-a716-446655440000",
      [f1, f2]
    );

    expect(postSpy).toHaveBeenCalledTimes(1);
    const [url, body, config] = postSpy.mock.calls[0];
    expect(url).toBe("/cases/550e8400-e29b-41d4-a716-446655440000/evidence");
    expect(body).toBeInstanceOf(FormData);
    expect(body.getAll("files")).toHaveLength(2);
    expect(config.headers["Content-Type"]).toBeUndefined();
    expect(result.uploaded_count).toBe(2);

    postSpy.mockRestore();
  });

  it("lists case evidence, fetches metadata, and verifies integrity", async () => {
    const getSpy = vi.spyOn(api, "get");

    getSpy.mockResolvedValueOnce({ data: { items: [], total: 0 } });
    await evidenceService.listCaseEvidence("case-1", { fileType: "csv" });
    expect(getSpy).toHaveBeenCalledWith("/cases/case-1/evidence", {
      params: { file_type: "csv" },
    });

    getSpy.mockResolvedValueOnce({ data: { id: "ev-1" } });
    await evidenceService.getEvidenceById("ev-1");
    expect(getSpy).toHaveBeenCalledWith("/evidence/ev-1");

    getSpy.mockResolvedValueOnce({ data: { integrity_status: "verified" } });
    const check = await evidenceService.verifyIntegrity("ev-1");
    expect(getSpy).toHaveBeenCalledWith("/evidence/ev-1/integrity");
    expect(check.integrity_status).toBe("verified");

    getSpy.mockRestore();
  });
});
