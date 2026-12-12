import { useCallback, useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Sidebar } from "./components/Sidebar";
import { Topbar } from "./components/Topbar";
import { ToastList } from "./components/Feedback";
import { fetchHealth } from "./services/api";
import Dashboard from "./pages/Dashboard";
import Inbox from "./pages/Inbox";
import TicketBoard from "./pages/TicketBoard";
import TicketDetails from "./pages/TicketDetails";
import Analytics from "./pages/Analytics";
import Settings from "./pages/Settings";

export default function App() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [apiStatus, setApiStatus] = useState(null);
  const [healthLoading, setHealthLoading] = useState(true);
  const [healthError, setHealthError] = useState("");
  const [toasts, setToasts] = useState([]);

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const pushToast = useCallback((toast) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setToasts((prev) => [...prev, { ...toast, id }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((item) => item.id !== id));
    }, 4000);
  }, []);

  const checkHealth = useCallback(
    async (notify = false) => {
      setHealthLoading(true);
      setHealthError("");
      try {
        const data = await fetchHealth();
        setApiStatus(data);
        if (notify) {
          pushToast({
            type: "success",
            title: "Backend connected",
            message: `${data.service} responded (${data.timezone}).`,
          });
        }
      } catch (err) {
        setApiStatus(null);
        const msg = err.message || "Unable to reach backend API.";
        setHealthError(msg);
        if (notify) {
          pushToast({
            type: "error",
            title: "Backend unreachable",
            message: msg,
          });
        }
      } finally {
        setHealthLoading(false);
      }
    },
    [pushToast]
  );

  useEffect(() => {
    checkHealth(false);
  }, [checkHealth]);

  return (
    <BrowserRouter>
      <div className="min-h-screen bg-[#f5f7fa] text-slate-900 flex">
        <Sidebar
          open={sidebarOpen}
          onClose={() => setSidebarOpen(false)}
          apiStatus={apiStatus}
        />

        <div className="flex-1 min-w-0 flex flex-col">
          <Topbar
            onMenuClick={() => setSidebarOpen(true)}
            apiStatus={apiStatus}
            onCheckHealth={() => checkHealth(true)}
          />

          <main className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto">
            <Routes>
              <Route
                path="/"
                element={
                  <Dashboard
                    apiStatus={apiStatus}
                    healthLoading={healthLoading}
                    healthError={healthError}
                    onRecheckHealth={() => checkHealth(true)}
                  />
                }
              />
              <Route path="/inbox" element={<Inbox onNotify={pushToast} />} />
              <Route path="/board" element={<TicketBoard onNotify={pushToast} />} />
              <Route path="/tickets/:ticketId" element={<TicketDetails onNotify={pushToast} />} />
              <Route path="/analytics" element={<Analytics />} />
              <Route path="/settings" element={<Settings onNotify={pushToast} />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </main>
        </div>

        <ToastList toasts={toasts} onDismiss={dismissToast} />
      </div>
    </BrowserRouter>
  );
}
