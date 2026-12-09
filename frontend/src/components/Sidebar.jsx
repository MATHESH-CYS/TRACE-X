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
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-forensic-border bg-forensic-surface transition-transform duration-200 lg:static lg:translate-x-0 ${
          isOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-forensic-border px-5">
          <NavLink to="/" onClick={onClose} className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-teal-500/30 bg-teal-500/10 text-teal-400">
              <Shield className="h-4 w-4" />
            </div>
            <div>
              <span className="block text-sm font-semibold tracking-tight text-slate-50">
                CyberTrace AI
              </span>
              <span className="block font-mono text-[10px] uppercase tracking-widest text-teal-400">
                Forensics Suite
              </span>
            </div>
          </NavLink>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close navigation menu"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-forensic-elevated hover:text-slate-200 lg:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav aria-label="Primary Sidebar Navigation" className="flex-1 space-y-6 overflow-y-auto px-3 py-4">
          {NAV_GROUPS.map((group) => (
            <div key={group.label}>
              <p className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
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
                              ? "border border-teal-500/30 bg-teal-500/10 text-teal-300"
                              : "border border-transparent text-slate-300 hover:bg-forensic-elevated hover:text-slate-100"
                          }`
                        }
                      >
                        <span className="flex items-center gap-2.5 truncate">
                          <Icon className="h-4 w-4 shrink-0" />
                          <span className="truncate">{item.label}</span>
                        </span>
                        {item.badge && (
                          <span className="ml-2 rounded border border-forensic-border bg-forensic-bg px-1.5 py-0.5 font-mono text-[10px] text-slate-400">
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
          <div className="rounded-lg border border-forensic-border bg-forensic-bg/70 px-3 py-2">
            <p className="font-mono text-[11px] text-slate-400">Milestone 1</p>
            <p className="text-xs font-medium text-slate-200">Foundation & Case API</p>
          </div>
        </div>
      </aside>
    </>
  );
}
