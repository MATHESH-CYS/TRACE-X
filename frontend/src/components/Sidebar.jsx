import { Shield, X } from "lucide-react";
import { NavLink } from "react-router-dom";
import { NAV_GROUPS } from "../utils/navigation";

export function Sidebar({ isOpen, onClose }) {
  return (
    <>
      {isOpen && (
        <div
          onClick={onClose}
          className="fixed inset-0 z-30 bg-black/60 backdrop-blur-xs lg:hidden"
          aria-hidden="true"
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-forensic-border bg-forensic-sidebar transition-transform duration-200 lg:static lg:translate-x-0 ${
          isOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-forensic-border px-5">
          <NavLink to="/" onClick={onClose} className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-forensic-accent/35 bg-forensic-accent/15 text-forensic-accent">
              <Shield className="h-4 w-4" />
            </div>
            <div>
              <span className="block font-display text-sm font-semibold tracking-tight text-forensic-ink">
                CyberTrace AI
              </span>
              <span className="block font-mono text-[10px] uppercase tracking-widest text-forensic-teal">
                Forensics Suite
              </span>
            </div>
          </NavLink>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close navigation menu"
            className="rounded-lg p-1.5 text-forensic-muted hover:bg-forensic-elevated hover:text-forensic-ink lg:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav aria-label="Primary Sidebar Navigation" className="flex-1 space-y-6 overflow-y-auto px-3 py-4">
          {NAV_GROUPS.map((group) => (
            <div key={group.label}>
              <p className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-forensic-muted">
                {group.label}
              </p>
              <ul className="space-y-1">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  return (
                    <li key={item.to}>
                      <NavLink
                        to={item.to}
                        end={item.end}
                        onClick={onClose}
                        className={({ isActive }) =>
                          `flex items-center justify-between rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                            isActive
                              ? "border border-forensic-accent/35 bg-forensic-accent/15 text-forensic-accent"
                              : "border border-transparent text-forensic-secondary hover:bg-forensic-elevated hover:text-forensic-ink"
                          }`
                        }
                      >
                        <span className="flex items-center gap-2.5 truncate">
                          <Icon className="h-4 w-4 shrink-0" />
                          <span className="truncate">{item.label}</span>
                        </span>
                        {item.badge && (
                          <span className="ml-2 rounded border border-forensic-border bg-forensic-bg px-1.5 py-0.5 font-mono text-[10px] text-forensic-muted">
                            {item.badge}
                          </span>
                        )}
                      </NavLink>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </nav>

        <div className="border-t border-forensic-border px-4 py-3">
          <div className="rounded-lg border border-forensic-border bg-forensic-bg/80 px-3 py-2">
            <p className="font-mono text-[11px] text-forensic-teal">Milestone 1</p>
            <p className="text-xs font-medium text-forensic-ink">Foundation &amp; Case API</p>
          </div>
        </div>
      </aside>
    </>
  );
}
