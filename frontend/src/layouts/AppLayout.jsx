import { useState } from "react";
import { Outlet } from "react-router-dom";
import { Header } from "../components/Header";
import { NotificationStack } from "../components/Notification";
import { Sidebar } from "../components/Sidebar";
import { useHealthStatus } from "../hooks/useHealthStatus";

export function AppLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const { health, refreshHealth } = useHealthStatus();

  return (
    <div className="flex min-h-screen bg-forensic-bg text-forensic-ink">
      <Sidebar isOpen={sidebarOpen} onClose={() => setSidebarOpen(false)} />

      <div className="flex min-w-0 flex-1 flex-col">
        <Header
          onOpenSidebar={() => setSidebarOpen(true)}
          health={health}
          onRefreshHealth={refreshHealth}
        />
        <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-7xl">
            <Outlet context={{ health, refreshHealth }} />
          </div>
        </main>
      </div>

      <NotificationStack />
    </div>
  );
}
