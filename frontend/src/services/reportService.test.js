import { describe, expect, it, vi } from "vitest";
import api from "./api";
import { reportService } from "./reportService";

describe("Report Service Integration", () => {
  it("fetches report overview, preview, and generates PDF blob download", async () => {
    const getSpy = vi.spyOn(api, "get");
    const postSpy = vi.spyOn(api, "post");

    getSpy.mockResolvedValueOnce({ data: { has_generated_report: false } });
    const overview = await reportService.getReportOverview("case-1");
    expect(getSpy).toHaveBeenCalledWith("/cases/case-1/report");
    expect(overview.has_generated_report).toBe(false);

    getSpy.mockResolvedValueOnce({ data: { report_version: "1.0" } });
    const preview = await reportService.getReportPreview("case-1", {
      analystNotes: "Checked",
    });
    expect(getSpy).toHaveBeenCalledWith("/cases/case-1/report/preview", {
      params: { analyst_notes: "Checked" },
    });
    expect(preview.report_version).toBe("1.0");

    const pdfBlob = new Blob(["%PDF-1.4"], { type: "application/pdf" });
    postSpy.mockResolvedValueOnce({
      data: pdfBlob,
      headers: {
        "content-disposition": 'attachment; filename="CyberTrace_Report_CT-1.pdf"',
        "x-report-id": "rep-1",
        "x-report-sha256": "abc123",
      },
    });
    const generated = await reportService.generateReportPdf("case-1", {
      analyst_notes: "Checked",
    });
    expect(postSpy).toHaveBeenCalledWith(
      "/cases/case-1/report/generate",
      { analyst_notes: "Checked" },
      { responseType: "blob", timeout: 60000 }
    );
    expect(generated.filename).toBe("CyberTrace_Report_CT-1.pdf");
    expect(generated.reportId).toBe("rep-1");

    getSpy.mockRestore();
    postSpy.mockRestore();
  });
});
