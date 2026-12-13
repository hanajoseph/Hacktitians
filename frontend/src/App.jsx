import { useCallback, useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Sidebar } from "./components/Sidebar";
import { Topbar } from "./components/Topbar";
import { LoadingState, ToastList } from "./components/Feedback";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { fetchHealth } from "./services/api";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Inbox from "./pages/Inbox";
import TicketBoard from "./pages/TicketBoard";
import Tickets from "./pages/Tickets";
import TicketDetails from "./pages/TicketDetails";
import IncidentRadar from "./pages/IncidentRadar";
import Analytics from "./pages/Analytics";
import Team from "./pages/Team";
import Settings from "./pages/Settings";
import FeedbackSubmit from "./pages/FeedbackSubmit";
import AdminDashboard from "./pages/AdminDashboard";
import AdminUsers from "./pages/AdminUsers";
import AdminFeedback from "./pages/AdminFeedback";
import AdminAnalytics from "./pages/AdminAnalytics";
import AdminSystem from "./pages/AdminSystem";

function WorkspaceShell() {
  const { isAuthenticated, loading, user, organization } = useAuth();
  const isPlatformAdmin = user?.role === "administrator" && !organization?.is_personal;
  const location = useLocation();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [apiStatus, setApiStatus] = useState(null);
  const [toasts, setToasts] = useState([]);
  const [workspaceVersion, setWorkspaceVersion] = useState(0);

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
        if (notify) {
          pushToast({
            type: "error",
            title: "Backend unreachable",
            message: err.message || "Unable to reach backend API.",
          });
        }
      }
    },
    [pushToast]
  );

  useEffect(() => {
    if (isAuthenticated) {
      checkHealth(false);
    }
  }, [isAuthenticated, checkHealth]);

  if (loading) {
    return (
      <div className="min-h-screen text-ink flex items-center justify-center p-6">
        <div className="w-full max-w-md">
          <LoadingState message="Verifying MailPilot workspace session..." rows={3} />
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }

  return (
    <div className="min-h-screen text-ink flex">
      <Sidebar
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        apiStatus={apiStatus}
        onOrgSwitched={(updatedOrg) => {
          setWorkspaceVersion((prev) => prev + 1);
          if (updatedOrg) {
            pushToast({
              type: "success",
              title: "Organization switched",
              message: `Now viewing ${updatedOrg.name}.`,
            });
          }
        }}
      />

      <div className="flex-1 min-w-0 flex flex-col">
        <Topbar
          onMenuClick={() => setSidebarOpen(true)}
          apiStatus={apiStatus}
          onCheckHealth={() => checkHealth(true)}
        />

        <main key={workspaceVersion} className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto">
          <Routes>
            <Route
              path="/"
              element={isPlatformAdmin ? <Navigate to="/admin" replace /> : <Dashboard />}
            />
            <Route path="/inbox" element={<Inbox onNotify={pushToast} />} />
            <Route path="/board" element={<TicketBoard onNotify={pushToast} />} />
            <Route path="/tickets" element={<Tickets onNotify={pushToast} />} />
            <Route path="/tickets/:ticketId" element={<TicketDetails onNotify={pushToast} />} />
            <Route path="/incidents" element={<IncidentRadar onNotify={pushToast} />} />
            <Route path="/analytics" element={<Analytics />} />
            <Route path="/feedback" element={<FeedbackSubmit onNotify={pushToast} />} />
            <Route path="/team" element={<Team />} />
            <Route path="/settings" element={<Settings onNotify={pushToast} />} />

            <Route
              path="/admin"
              element={isPlatformAdmin ? <AdminDashboard /> : <Navigate to="/" replace />}
            />
            <Route
              path="/admin/users"
              element={
                isPlatformAdmin ? <AdminUsers onNotify={pushToast} /> : <Navigate to="/" replace />
              }
            />
            <Route
              path="/admin/analytics"
              element={isPlatformAdmin ? <AdminAnalytics /> : <Navigate to="/" replace />}
            />
            <Route
              path="/admin/feedback"
              element={
                isPlatformAdmin ? <AdminFeedback onNotify={pushToast} /> : <Navigate to="/" replace />
              }
            />
            <Route
              path="/admin/system"
              element={isPlatformAdmin ? <AdminSystem /> : <Navigate to="/" replace />}
            />
            <Route
              path="/admin/settings"
              element={
                isPlatformAdmin ? <Settings onNotify={pushToast} /> : <Navigate to="/" replace />
              }
            />

            <Route
              path="*"
              element={<Navigate to={isPlatformAdmin ? "/admin" : "/"} replace />}
            />
          </Routes>
        </main>
      </div>

      <ToastList toasts={toasts} onDismiss={dismissToast} />
    </div>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <BrowserRouter>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route path="/*" element={<WorkspaceShell />} />
          </Routes>
        </AuthProvider>
      </BrowserRouter>
    </ThemeProvider>
  );
}
