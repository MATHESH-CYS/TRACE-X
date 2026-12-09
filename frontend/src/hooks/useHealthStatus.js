import { useCallback, useEffect, useState } from "react";
import { caseService } from "../services/caseService";

export function useHealthStatus() {
  const [health, setHealth] = useState({
    state: "checking",
    data: null,
    error: null,
  });

  const refreshHealth = useCallback(async () => {
    setHealth((prev) => ({ ...prev, state: "checking", error: null }));
    try {
      const data = await caseService.checkHealth();
      setHealth({
        state: data?.status === "healthy" ? "healthy" : "degraded",
        data,
        error: null,
      });
    } catch (err) {
      setHealth({
        state: "offline",
        data: null,
        error: err.message,
      });
    }
  }, []);

  useEffect(() => {
    refreshHealth();
  }, [refreshHealth]);

  return { health, refreshHealth };
}
