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
    heading: "Analytics & Admin",
    items: [
      { to: "/analytics", label: "Analytics", icon: BarChart3 },
      { to: "/team", label: "Team", icon: Users },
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
    <div className="flex h-full flex-col bg-nav/90 backdrop-blur-xl text-ink">
      <div className="flex items-center justify-between px-5 py-4 border-b border-electric/15">
        <div className="flex items-center gap-3">
          <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-royal to-electric border border-neon/45 flex items-center justify-center text-ink shadow-[0_0_20px_rgba(22,139,255,0.4)]">
            <Mail className="h-4.5 w-4.5" />
          </div>
          <div>
            <div className="text-base font-semibold tracking-tight text-ink flex items-center gap-1.5">
              <span>MailPilot</span>
              <span className="text-xs font-semibold text-neon">AI</span>
            </div>
            <div className="text-[11px] font-medium text-ink-muted">Command Centre</div>
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close navigation"
          className="lg:hidden rounded-lg p-1.5 text-ink-muted hover:bg-surface hover:text-ink"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {/* Active Organization Workspace & Admin Switcher */}
      <div className="px-4 pt-4">
        <div className="rounded-xl border border-electric/25 bg-surface/75 px-3 py-2.5 space-y-1 shadow-[0_6px_18px_rgba(3,9,22,0.5)]">
          <div className="flex items-center gap-2.5">
            <Building2 className="h-4 w-4 text-neon shrink-0" />
            <div className="min-w-0 flex-1">
              {canSwitchOrg ? (
                <select
                  aria-label="Switch organization workspace"
                  value={organization?.id || ""}
                  disabled={switching}
                  onChange={handleOrgChange}
                  className="w-full rounded bg-canvas text-xs font-medium text-ink border border-electric/30 px-1.5 py-1 focus:outline-none focus:border-neon disabled:opacity-60"
                >
                  {organizations.map((org) => (
                    <option key={org.id} value={org.id} className="bg-nav text-ink">
                      {org.name}
                    </option>
                  ))}
                </select>
              ) : (
                <div className="text-xs font-medium text-ink truncate">
                  {organization?.name || "MailPilot Demo Ops"}
                </div>
              )}
              <div className="text-[11px] text-ink-muted truncate mt-0.5 capitalize">
                {organization ? `${organization.industry} • ${organization.org_type}` : "PS01 Support Triage"}
              </div>
            </div>
          </div>
        </div>
      </div>

      <nav className="flex-1 px-3 py-4 space-y-5 overflow-y-auto" aria-label="Primary Navigation">
        {NAV_GROUPS.map((group) => (
          <div key={group.heading} className="space-y-1">
            <div className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-widest text-ink-muted/75">
              {group.heading}
            </div>
            {group.items.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                onClick={onClose}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-all ${
                    isActive
                      ? "me-nav-active text-ink"
                      : "text-ink-muted border border-transparent hover:bg-surface/75 hover:text-ink"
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

      <div className="p-4 border-t border-electric/15">
        <div className="rounded-xl bg-surface/75 border border-electric/20 px-3 py-2.5">
          <div className="flex items-center justify-between text-xs">
            <span className="text-ink-muted">Engine Status</span>
            <span
              className={`inline-flex items-center gap-1.5 font-medium ${
                statusOnline ? "text-[#22C55E]" : "text-[#FACC15]"
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  statusOnline ? "bg-[#22C55E] shadow-[0_0_8px_#22C55E]" : "bg-[#FACC15]"
                }`}
              />
              {statusOnline ? "Live" : "Checking"}
            </span>
          </div>
          {apiStatus?.timezone && (
            <div className="mt-1 text-[11px] text-ink-muted">TZ: {apiStatus.timezone}</div>
          )}
        </div>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden lg:block w-64 shrink-0 border-r border-electric/20">
        <div className="sticky top-0 h-screen">{navContent}</div>
      </aside>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div
            className="fixed inset-0 bg-canvas/80 backdrop-blur-sm"
            aria-hidden="true"
            onClick={onClose}
          />
          <aside className="relative z-50 w-64 max-w-[80vw] h-full shadow-2xl border-r border-electric/25">
            {navContent}
          </aside>
        </div>
      )}
    </>
  );
}
