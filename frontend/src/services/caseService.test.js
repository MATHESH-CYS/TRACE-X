import { describe, expect, it, vi } from "vitest";
import api, { API_BASE_URL, normalizeApiError } from "./api";
import { caseService } from "./caseService";

describe("Frontend API Integration", () => {
  it("configures centralized Axios baseURL and JSON headers", () => {
    expect(API_BASE_URL).toContain("/api/v1");
    expect(api.defaults.baseURL).toBe(API_BASE_URL);
    expect(api.defaults.headers["Content-Type"]).toBe("application/json");
  });

  it("calls /health, /cases, and /cases/:id through the centralized client", async () => {
    const getSpy = vi.spyOn(api, "get");
    const postSpy = vi.spyOn(api, "post");

    getSpy.mockResolvedValueOnce({
      data: { status: "healthy", database: "connected" },
    });
    const health = await caseService.checkHealth();
    expect(getSpy).toHaveBeenCalledWith("/health");
    expect(health.status).toBe("healthy");

    postSpy.mockResolvedValueOnce({
      data: { id: "550e8400-e29b-41d4-a716-446655440000", title: "Test Case" },
    });
    const created = await caseService.createCase({ title: "Test Case" });
    expect(postSpy).toHaveBeenCalledWith("/cases", { title: "Test Case" });
    expect(created.title).toBe("Test Case");

    getSpy.mockResolvedValueOnce({
      data: { items: [created], total: 1 },
    });
    const list = await caseService.listCases({ status: "open", search: "Test" });
    expect(getSpy).toHaveBeenCalledWith("/cases", {
      params: { status: "open", search: "Test" },
    });
    expect(list.total).toBe(1);

    getSpy.mockResolvedValueOnce({ data: created });
    const fetched = await caseService.getCaseById(created.id);
    expect(getSpy).toHaveBeenCalledWith(`/cases/${created.id}`);
    expect(fetched.id).toBe(created.id);

    getSpy.mockRestore();
    postSpy.mockRestore();
  });

  it("normalizes backend structured error responses cleanly", () => {
    const message = normalizeApiError({
      response: {
        data: {
          error: {
            code: "NOT_FOUND",
            message: "Case not found",
          },
        },
      },
    });
    expect(message).toBe("Case not found");
  });
});
