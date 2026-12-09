import { useContext } from "react";
import { CaseContext } from "../app/CaseContext";

export function useCaseContext() {
  const ctx = useContext(CaseContext);
  if (!ctx) {
    throw new Error("useCaseContext must be used inside a CaseProvider.");
  }
  return ctx;
}
