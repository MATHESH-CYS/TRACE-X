import { Activity, Briefcase, Menu, RefreshCw, XCircle } from "lucide-react";
import { Link } from "react-router-dom";
import { useCaseContext } from "../hooks/useCaseContext";
import { StatusBadge } from "./StatusBadge";

export function Header({ onOpenSidebar, health, onRefreshHealth }) {
  const { activeCase, clearActiveCase } = useCaseContext();

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-4 border-b border-forensic-border bg-forensic-surface/90 px-4 backdrop-blur-md sm:px-6">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onOpenSidebar}
          aria-label="Open navigation menu"
          className="rounded-lg border border-forensic-border bg-forensic-elevated p-2 text-slate-300 hover:text-white lg:hidden"
        >
          <Menu className="h-4 w-4" />
        </button>

        <div className="flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-card px-3 py-1.5">
          <Briefcase className="h-3.5 w-3.5 text-teal-400" />
          <span className="hidden text-xs text-slate-400 sm:inline">Active Case:</span>
          {activeCase ? (
            <div className="flex items-center gap-2">
              <Link
                to={`/cases/${activeCase.id}`}
                className="font-mono text-xs font-medium text-teal-300 hover:underline"
              >
                {activeCase.case_number}
              </Link>
              <span className="hidden max-w-[180px] truncate text-xs text-slate-200 md:inline">
                {activeCase.title}
              </span>
              <button
                type="button"
                onClick={clearActiveCase}
                title="Clear active case context"
                aria-label="Clear active case context"
                className="text-slate-400 transition-colors hover:text-slate-200"
              >
                <XCircle className="h-3.5 w-3.5" />
              </button>
            </div>
          ) : (
            <Link
              to="/investigations"
              className="text-xs text-slate-300 transition-colors hover:text-teal-300"
            >
              None selected
            </Link>
          )}
        </div>
      </div>

      <div className="flex items-center gap-2.5">
        <div className="flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-card px-3 py-1.5">
          <Activity className="h-3.5 w-3.5 text-slate-400" />
          <span className="hidden text-xs text-slate-400 sm:inline">API:</span>
          <StatusBadge value={health.state} />
          <button
            type="button"
            onClick={onRefreshHealth}
            title="Re-check backend health"
            aria-label="Re-check backend health"
            className="text-slate-400 transition-colors hover:text-slate-200"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </header>
  );
}
