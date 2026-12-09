import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";
import { useNotifications } from "../hooks/useNotifications";

const TYPE_STYLES = {
  success: {
    border: "border-status-success/40 bg-forensic-card text-forensic-ink",
    icon: CheckCircle2,
    iconColor: "text-status-success",
  },
  error: {
    border: "border-status-critical/40 bg-forensic-card text-forensic-ink",
    icon: AlertCircle,
    iconColor: "text-status-critical",
  },
  info: {
    border: "border-status-info/40 bg-forensic-card text-forensic-ink",
    icon: Info,
    iconColor: "text-status-info",
  },
};

export function NotificationStack() {
  const { notifications, dismissNotification } = useNotifications();

  if (notifications.length === 0) return null;

  return (
    <div
      aria-live="polite"
      className="fixed bottom-4 right-4 z-50 flex w-full max-w-sm flex-col gap-2.5 px-4 sm:px-0"
    >
      {notifications.map((item) => {
        const config = TYPE_STYLES[item.type] || TYPE_STYLES.info;
        const Icon = config.icon;
        return (
          <div
            key={item.id}
            role="status"
            className={`flex items-start gap-3 rounded-xl border p-3.5 shadow-xl backdrop-blur-md ${config.border}`}
          >
            <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${config.iconColor}`} />
            <div className="min-w-0 flex-1">
              {item.title && (
                <p className="text-xs font-semibold tracking-wide text-forensic-ink">{item.title}</p>
              )}
              {item.message && (
                <p className="mt-0.5 text-xs text-forensic-secondary">{item.message}</p>
              )}
            </div>
            <button
              type="button"
              onClick={() => dismissNotification(item.id)}
              aria-label="Dismiss notification"
              className="rounded p-0.5 text-forensic-muted transition-opacity hover:text-forensic-ink"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
