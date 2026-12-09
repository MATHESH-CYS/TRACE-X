import { createContext, useCallback, useState } from "react";

export const NotificationContext = createContext(null);

let nextId = 1;

export function NotificationProvider({ children }) {
  const [notifications, setNotifications] = useState([]);

  const dismissNotification = useCallback((id) => {
    setNotifications((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const notify = useCallback(
    ({ type = "info", title, message, durationMs = 4500 }) => {
      const id = nextId++;
      setNotifications((prev) => [...prev, { id, type, title, message }]);
      if (durationMs > 0) {
        setTimeout(() => {
          dismissNotification(id);
        }, durationMs);
      }
      return id;
    },
    [dismissNotification]
  );

  return (
    <NotificationContext.Provider
      value={{ notifications, notify, dismissNotification }}
    >
      {children}
    </NotificationContext.Provider>
  );
}
