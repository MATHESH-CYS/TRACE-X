import { useState } from "react";
import { ArrowLeft, Save } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { PageHeader } from "../components/PageHeader";
import { useCaseContext } from "../hooks/useCaseContext";
import { useNotifications } from "../hooks/useNotifications";
import { caseService } from "../services/caseService";

export function CreateInvestigationPage() {
  const navigate = useNavigate();
  const { setActiveCase } = useCaseContext();
  const { notify } = useNotifications();

  const [form, setForm] = useState({
    title: "",
    case_number: "",
    priority: "medium",
    status: "open",
    lead_investigator: "",
    description: "",
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  const handleChange = (event) => {
    const { name, value } = event.target;
    setForm((prev) => ({ ...prev, [name]: value }));
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError(null);

    if (form.title.trim().length < 3) {
      setError("Title must contain at least 3 characters.");
      return;
    }

    setSubmitting(true);
    try {
      const created = await caseService.createCase({
        title: form.title.trim(),
        case_number: form.case_number.trim() || null,
        priority: form.priority,
        status: form.status,
        lead_investigator: form.lead_investigator.trim() || null,
        description: form.description.trim() || null,
      });
      setActiveCase(created);
      notify({
        type: "success",
        title: "Case Created",
        message: `${created.case_number} has been created and persisted.`,
      });
      navigate(`/cases/${created.id}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Create Investigation"
        subtitle="Register a new digital forensics case in the local SQLite repository."
        breadcrumbs={[
          { label: "Dashboard", to: "/" },
          { label: "Investigations", to: "/investigations" },
          { label: "Create" },
        ]}
        actions={
          <Link
            to="/investigations"
            className="inline-flex items-center gap-2 rounded-lg border border-forensic-border bg-forensic-card px-3.5 py-2 text-xs font-medium text-forensic-ink hover:bg-forensic-elevated"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to List
          </Link>
        }
      />

      <form
        onSubmit={handleSubmit}
        className="max-w-3xl rounded-xl border border-forensic-border bg-forensic-card p-6"
      >
        {error && (
          <div className="mb-5 rounded-lg border border-status-critical/40 bg-status-critical/10 px-4 py-3 text-sm text-status-critical">
            {error}
          </div>
        )}

        <div className="grid gap-5 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <label className="mb-1.5 block text-xs font-medium text-forensic-secondary">
              Investigation Title *
            </label>
            <input
              type="text"
              name="title"
              required
              value={form.title}
              onChange={handleChange}
              placeholder="e.g., Compromised Service Account Lateral Movement"
              className="w-full rounded-lg border border-forensic-border bg-forensic-bg px-3.5 py-2.5 text-sm text-forensic-ink placeholder:text-forensic-muted focus:border-forensic-accent focus:outline-none"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-forensic-secondary">
              Case Number (optional)
            </label>
            <input
              type="text"
              name="case_number"
              value={form.case_number}
              onChange={handleChange}
              placeholder="Auto-generated (CT-YYYY-XXXXXX)"
              className="w-full rounded-lg border border-forensic-border bg-forensic-bg px-3.5 py-2.5 font-mono text-sm text-forensic-ink placeholder:text-forensic-muted focus:border-forensic-accent focus:outline-none"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-forensic-secondary">
              Lead Investigator
            </label>
            <input
              type="text"
              name="lead_investigator"
              value={form.lead_investigator}
              onChange={handleChange}
              placeholder="Analyst full name"
              className="w-full rounded-lg border border-forensic-border bg-forensic-bg px-3.5 py-2.5 text-sm text-forensic-ink placeholder:text-forensic-muted focus:border-forensic-accent focus:outline-none"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-forensic-secondary">
              Status
            </label>
            <select
              name="status"
              value={form.status}
              onChange={handleChange}
              className="w-full rounded-lg border border-forensic-border bg-forensic-bg px-3.5 py-2.5 text-sm text-forensic-ink focus:border-forensic-accent focus:outline-none"
            >
              <option value="open">Open</option>
              <option value="active">Active</option>
              <option value="in_review">In Review</option>
              <option value="closed">Closed</option>
              <option value="archived">Archived</option>
            </select>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-forensic-secondary">
              Priority
            </label>
            <select
              name="priority"
              value={form.priority}
              onChange={handleChange}
              className="w-full rounded-lg border border-forensic-border bg-forensic-bg px-3.5 py-2.5 text-sm text-forensic-ink focus:border-forensic-accent focus:outline-none"
            >
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </select>
          </div>

          <div className="sm:col-span-2">
            <label className="mb-1.5 block text-xs font-medium text-forensic-secondary">
              Case Description &amp; Scope
            </label>
            <textarea
              name="description"
              rows={4}
              value={form.description}
              onChange={handleChange}
              placeholder="Document incident background, scope, and initial hypotheses..."
              className="w-full rounded-lg border border-forensic-border bg-forensic-bg px-3.5 py-2.5 text-sm text-forensic-ink placeholder:text-forensic-muted focus:border-forensic-accent focus:outline-none"
            />
          </div>
        </div>

        <div className="mt-6 flex items-center justify-end gap-3 border-t border-forensic-border pt-5">
          <Link
            to="/investigations"
            className="rounded-lg border border-forensic-border bg-forensic-elevated px-4 py-2 text-xs font-medium text-forensic-ink hover:bg-forensic-border"
          >
            Cancel
          </Link>
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-lg bg-forensic-accent px-5 py-2 text-xs font-semibold text-forensic-bg transition-colors hover:bg-status-high disabled:opacity-60"
          >
            <Save className="h-4 w-4" />
            {submitting ? "Creating Case..." : "Create Investigation"}
          </button>
        </div>
      </form>
    </div>
  );
}
