import { Link } from "react-router-dom";
import { EmptyState } from "./EmptyState";
import { PageHeader } from "./PageHeader";
import { StatusBadge } from "./StatusBadge";
import { useCaseContext } from "../hooks/useCaseContext";

export function PlannedModulePage({
  title,
  subtitle,
  breadcrumbLabel,
  milestone,
  icon,
  emptyTitle,
  emptyDescription,
  children,
}) {
  const { activeCase } = useCaseContext();

  return (
    <div>
      <PageHeader
        title={title}
        subtitle={subtitle}
        breadcrumbs={[
          { label: "Dashboard", to: "/" },
          { label: breadcrumbLabel || title },
        ]}
        actions={<StatusBadge value="planned" label={`Planned: ${milestone}`} />}
      />

      {activeCase ? (
        <div className="mb-5 flex items-center justify-between rounded-xl border border-forensic-border bg-forensic-card px-4 py-3 text-xs">
          <span className="text-forensic-secondary">
            Scoped to active case{" "}
            <span className="font-mono font-semibold text-forensic-teal">
              {activeCase.case_number}
            </span>{" "}
            — {activeCase.title}
          </span>
          <Link
            to={`/cases/${activeCase.id}`}
            className="font-medium text-forensic-accent hover:text-status-high"
          >
            Inspect Case →
          </Link>
        </div>
      ) : (
        <div className="mb-5 flex items-center justify-between rounded-xl border border-forensic-border bg-forensic-surface px-4 py-3 text-xs text-forensic-muted">
          <span>No active case selected. Select or create an investigation to prepare context.</span>
          <Link
            to="/investigations"
            className="font-medium text-forensic-accent hover:text-status-high"
          >
            Browse Cases →
          </Link>
        </div>
      )}

      {children && <div className="mb-6">{children}</div>}

      <EmptyState
        icon={icon}
        title={emptyTitle}
        description={emptyDescription}
        badge={<StatusBadge value="planned" label={`Available in ${milestone}`} />}
      />
    </div>
  );
}
