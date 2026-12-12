import { NavLink } from "react-router-dom";
import { useState } from "react";
import {
  Activity,
  BarChart3,
  Building2,
  Columns3,
  Inbox,
  LayoutDashboard,
  Mail,
  Settings,
  Ticket,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

const NAV_GROUPS = [
  {
    heading: "Overview",
    items: [
      { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
      { to: "/inbox", label: "Smart Inbox", icon: Inbox },
    ],
  },
  {
    heading: "Triage & Pulse",
    items: [
      { to: "/board", label: "Action Board", icon: Columns3 },
      { to: "/tickets", label: "Tickets", icon: Ticket },
      { to: "/incidents", label: "Incident Radar", icon: Activity },
    ],
  },
  {
    heading: "Analytics & System",
    items: [
      { to: "/analytics", label: "Analytics", icon: BarChart3 },
      { to: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

export function Sidebar({ open, onClose, apiStatus, onOrgSwitched }) {
  const statusOnline = apiStatus?.status === "ok";
  const { user, organization, organizations, switchOrg } = useAuth();
  const [switching, setSwitching] = useState(false);
  const canSwitchOrg = user?.role === "administrator" && organizations.length > 1;

  async function handleOrgChange(e) {
    const nextId = Number(e.target.value);
    if (!nextId || nextId === organization?.id) return;
    setSwitching(true);
    try {
      const updated = await switchOrg(nextId);
      onOrgSwitched?.(updated);
    } finally {
      setSwitching(false);
    }
  }

  const navContent = (
    <div className="flex h-full flex-col bg-[#101B2D] text-[#F7F8FA]">
      <div className="flex items-center justify-between px-5 py-4 border-b border-white/10">
        <div className="flex items-center gap-3">
          <div className="h-9 w-9 rounded-xl bg-[#20B8C0] flex items-center justify-center text-[#101B2D] shadow-sm">
            <Mail className="h-4 w-4" />
          </div>
          <div>
            <div className="text-base font-semibold tracking-tight text-[#F7F8FA] flex items-center gap-1.5">
              <span>MailPilot</span>
              <span className="text-[11px] font-semibold text-[#20B8C0]">AI</span>
            </div>
            <div className="text-[11px] font-medium text-slate-300">Operations Desk</div>
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close navigation"
          className="lg:hidden rounded-lg p-1.5 text-slate-300 hover:bg-[#182740] hover:text-white"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {/* Active Organization Workspace & Admin Switcher */}
      <div className="px-4 pt-4">
        <div className="rounded-xl border border-white/10 bg-[#182740] px-3 py-2.5 space-y-1">
          <div className="flex items-center gap-2.5">
            <Building2 className="h-4 w-4 text-[#20B8C0] shrink-0" />
            <div className="min-w-0 flex-1">
              {canSwitchOrg ? (
                <select
                  aria-label="Switch organization workspace"
                  value={organization?.id || ""}
                  disabled={switching}
                  onChange={handleOrgChange}
                  className="w-full rounded bg-[#101B2D] text-xs font-medium text-[#F7F8FA] border border-white/15 px-1.5 py-1 focus:outline-none focus:border-[#20B8C0] disabled:opacity-60"
                >
                  {organizations.map((org) => (
                    <option key={org.id} value={org.id} className="bg-[#101B2D] text-[#F7F8FA]">
                      {org.name}
                    </option>
                  ))}
                </select>
              ) : (
                <div className="text-xs font-medium text-[#F7F8FA] truncate">
                  {organization?.name || "MailPilot Demo Ops"}
                </div>
              )}
              <div className="text-[11px] text-slate-300 truncate mt-0.5 capitalize">
                {organization ? `${organization.industry} • ${organization.org_type}` : "PS01 Support Triage"}
              </div>
            </div>
          </div>
        </div>
      </div>

      <nav className="flex-1 px-3 py-4 space-y-5 overflow-y-auto" aria-label="Primary Navigation">
        {NAV_GROUPS.map((group) => (
          <div key={group.heading} className="space-y-1">
            <div className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-widest text-slate-400">
              {group.heading}
            </div>
            {group.items.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                onClick={onClose}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-colors ${
                    isActive
                      ? "me-nav-active text-white"
                      : "text-slate-300 border border-transparent hover:bg-[#182740] hover:text-white"
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{label}</span>
              </NavLink>
            ))}
          </div>
        ))}
      </nav>

      <div className="p-4 border-t border-white/10">
        <div className="rounded-xl bg-[#182740] border border-white/10 px-3 py-2.5">
          <div className="flex items-center justify-between text-xs">
            <span className="text-slate-300">Engine Status</span>
            <span
              className={`inline-flex items-center gap-1.5 font-medium ${
                statusOnline ? "text-[#20B8C0]" : "text-[#F59E0B]"
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  statusOnline ? "bg-[#20B8C0]" : "bg-[#F59E0B]"
                }`}
              />
              {statusOnline ? "Live" : "Checking"}
            </span>
          </div>
          {apiStatus?.timezone && (
            <div className="mt-1 text-[11px] text-slate-300">TZ: {apiStatus.timezone}</div>
          )}
        </div>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden lg:block w-64 shrink-0 border-r border-[#1E2F4A]">
        <div className="sticky top-0 h-screen">{navContent}</div>
      </aside>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div
            className="fixed inset-0 bg-[#101B2D]/60 backdrop-blur-sm"
            aria-hidden="true"
            onClick={onClose}
          />
          <aside className="relative z-50 w-64 max-w-[80vw] h-full shadow-2xl">
            {navContent}
          </aside>
        </div>
      )}
    </>
  );
}
