import { Activity, Briefcase, Menu, RefreshCw, XCircle } from "lucide-react";
import { Link } from "react-router-dom";
import { useCaseContext } from "../hooks/useCaseContext";
import { StatusBadge } from "./StatusBadge";

export function Header({ onOpenSidebar, health, onRefreshHealth }) {
  const { activeCase, clearActiveCase } = useCaseContext();

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-4 border-b border-forensic-border bg-forensic-header/95 px-4 backdrop-blur-md sm:px-6">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onOpenSidebar}
          aria-label="Open navigation menu"
          className="rounded-lg border border-forensic-border bg-forensic-elevated p-2 text-forensic-secondary hover:text-forensic-ink lg:hidden"
        >
          <Menu className="h-4 w-4" />
        </button>

        <div className="flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-card px-3 py-1.5">
          <Briefcase className="h-3.5 w-3.5 text-forensic-accent" />
          <span className="hidden text-xs text-forensic-muted sm:inline">Active Case:</span>
          {activeCase ? (
            <div className="flex items-center gap-2">
              <Link
                to={`/cases/${activeCase.id}`}
                className="font-mono text-xs font-medium text-forensic-teal hover:underline"
              >
                {activeCase.case_number}
              </Link>
              <span className="hidden max-w-[180px] truncate text-xs text-forensic-ink md:inline">
                {activeCase.title}
              </span>
              <button
                type="button"
                onClick={clearActiveCase}
                title="Clear active case context"
                aria-label="Clear active case context"
                className="text-forensic-muted transition-colors hover:text-forensic-ink"
              >
                <XCircle className="h-3.5 w-3.5" />
              </button>
            </div>
          ) : (
            <Link
              to="/investigations"
              className="text-xs text-forensic-secondary transition-colors hover:text-forensic-accent"
            >
              None selected
            </Link>
          )}
        </div>
      </div>

      <div className="flex items-center gap-2.5">
        <div className="flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-card px-3 py-1.5">
          <Activity className="h-3.5 w-3.5 text-forensic-teal" />
          <span className="hidden text-xs text-forensic-muted sm:inline">API:</span>
          <StatusBadge value={health.state} />
          <button
            type="button"
            onClick={onRefreshHealth}
            title="Re-check backend health"
            aria-label="Re-check backend health"
            className="text-forensic-muted transition-colors hover:text-forensic-ink"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </header>
  );
}
