import { createContext, useCallback, useEffect, useState } from "react";

const STORAGE_KEY = "cybertrace.activeCase";

export const CaseContext = createContext(null);

export function CaseProvider({ children }) {
  const [activeCase, setActiveCaseState] = useState(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });

  useEffect(() => {
    try {
      if (activeCase) {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(activeCase));
      } else {
        localStorage.removeItem(STORAGE_KEY);
      }
    } catch {
      // Ignore storage failures in restricted browser environments.
    }
  }, [activeCase]);

  const setActiveCase = useCallback((caseRecord) => {
    setActiveCaseState(caseRecord || null);
  }, []);

  const clearActiveCase = useCallback(() => {
    setActiveCaseState(null);
  }, []);

  return (
    <CaseContext.Provider value={{ activeCase, setActiveCase, clearActiveCase }}>
      {children}
    </CaseContext.Provider>
  );
}
