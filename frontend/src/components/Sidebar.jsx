import { NavLink } from "react-router-dom";
import {
  BarChart3,
  Columns3,
  Inbox,
  LayoutDashboard,
  Mail,
  Settings,
  X,
} from "lucide-react";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/inbox", label: "Smart Inbox", icon: Inbox },
  { to: "/board", label: "Action Board", icon: Columns3 },
  { to: "/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function Sidebar({ open, onClose, apiStatus }) {
  const statusOnline = apiStatus?.status === "ok";

  const navContent = (
    <div className="flex h-full flex-col bg-[#081022] text-slate-100">
      <div className="flex items-center justify-between px-5 py-5 border-b border-slate-800/80">
        <div className="flex items-center gap-3">
          <div className="h-9 w-9 rounded-lg bg-gradient-to-br from-cyan-400 to-teal-500 flex items-center justify-center text-slate-950 shadow-sm">
            <Mail className="h-5 w-5" />
          </div>
          <div>
            <div className="text-base font-semibold tracking-tight text-white">MailPilot</div>
            <div className="text-[11px] font-medium text-cyan-300">Triage &amp; Action OS</div>
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close navigation"
          className="lg:hidden rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav className="flex-1 px-3 py-5 space-y-1.5" aria-label="Primary Navigation">
        {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={onClose}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3.5 py-2.5 text-sm font-medium transition ${
                isActive
                  ? "bg-gradient-to-r from-cyan-500/20 to-teal-500/15 text-cyan-300 border border-cyan-400/30 shadow-sm"
                  : "text-slate-300 hover:bg-slate-900/80 hover:text-white border border-transparent"
              }`
            }
          >
            <Icon className="h-4 w-4 shrink-0" />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="p-4 border-t border-slate-800/80">
        <div className="rounded-lg bg-slate-900/90 border border-slate-800 px-3 py-2.5">
          <div className="flex items-center justify-between text-xs">
            <span className="text-slate-400">Backend API</span>
            <span
              className={`inline-flex items-center gap-1.5 font-medium ${
                statusOnline ? "text-teal-400" : "text-amber-300"
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  statusOnline ? "bg-teal-400" : "bg-amber-400"
                }`}
              />
              {statusOnline ? "Connected" : "Checking / Offline"}
            </span>
          </div>
          {apiStatus?.timezone && (
            <div className="mt-1 text-[11px] text-slate-500">TZ: {apiStatus.timezone}</div>
          )}
        </div>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop persistent sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 border-r border-slate-800">
        <div className="sticky top-0 h-screen">{navContent}</div>
      </aside>

      {/* Mobile slide-over drawer */}
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div
            className="fixed inset-0 bg-slate-950/60"
            aria-hidden="true"
            onClick={onClose}
          />
          <aside className="relative z-50 w-64 max-w-[80vw] h-full shadow-2xl">{navContent}</aside>
        </div>
      )}
    </>
  );
}
