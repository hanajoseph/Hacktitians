import { NavLink, useLocation } from "react-router-dom";
import { useState } from "react";
import {
  Activity,
  BarChart3,
  Building2,
  Columns3,
  Inbox,
  LayoutDashboard,
  LogOut,
  Mail,
  MessageSquareHeart,
  Server,
  Settings,
  ShieldCheck,
  Sparkles,
  Ticket,
  UserCheck,
  UserX,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

const USER_NAV_GROUPS = [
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
    heading: "Analytics & Feedback",
    items: [
      { to: "/analytics", label: "Analytics", icon: BarChart3 },
      { to: "/feedback", label: "Send Feedback", icon: MessageSquareHeart },
      { to: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

const ADMIN_NAV_GROUPS = [
  {
    heading: "Platform Overview",
    items: [
      { to: "/admin", label: "Admin Dashboard", icon: LayoutDashboard, end: true },
    ],
  },
  {
    heading: "User Management",
    items: [
      { to: "/admin/users", label: "All Users", icon: Users, exactQuery: "" },
      { to: "/admin/users?status=active", label: "Active Accounts", icon: UserCheck, exactQuery: "?status=active" },
      { to: "/admin/users?status=inactive", label: "Inactive Accounts", icon: UserX, exactQuery: "?status=inactive" },
    ],
  },
  {
    heading: "Platform Analytics",
    items: [
      { to: "/admin/analytics", label: "Platform Analytics", icon: BarChart3 },
    ],
  },
  {
    heading: "Customer Experience",
    items: [
      { to: "/admin/feedback", label: "Reviews & Feedback", icon: MessageSquareHeart, exactQuery: "" },
      { to: "/admin/feedback?category=Feature+Request", label: "Feature Requests", icon: Sparkles, exactQuery: "?category=Feature+Request" },
    ],
  },
  {
    heading: "System Management",
    items: [
      { to: "/admin/system", label: "System Health", icon: Server, exactQuery: "" },
      { to: "/admin/system?tab=audit", label: "Audit & Error Logs", icon: ShieldCheck, exactQuery: "?tab=audit" },
    ],
  },
  {
    heading: "Administration",
    items: [
      { to: "/admin/settings", label: "Admin Profile & Settings", icon: Settings },
    ],
  },
];

export function Sidebar({ open, onClose, apiStatus, onOrgSwitched }) {
  const statusOnline = apiStatus?.status === "ok";
  const location = useLocation();
  const { user, organization, organizations, switchOrg, logout } = useAuth();
  const [switching, setSwitching] = useState(false);
  const isPlatformAdmin = user?.role === "administrator" && !organization?.is_personal;
  const navGroups = isPlatformAdmin ? ADMIN_NAV_GROUPS : USER_NAV_GROUPS;
  const canSwitchOrg = !isPlatformAdmin && user?.role === "administrator" && organizations.length > 1;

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

  function isLinkActive(item, routerIsActive) {
    if (item.exactQuery !== undefined) {
      const basePath = item.to.split("?")[0];
      return location.pathname === basePath && location.search === item.exactQuery;
    }
    return routerIsActive;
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
            <div className="text-[11px] font-medium text-slate-300">
              {isPlatformAdmin ? "Platform Administration" : "Personal Desk"}
            </div>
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

      {/* Active Scope Card */}
      <div className="px-4 pt-4">
        <div className="rounded-xl border border-white/10 bg-[#182740] px-3 py-2.5 space-y-1">
          <div className="flex items-center gap-2.5">
            {isPlatformAdmin ? (
              <ShieldCheck className="h-4 w-4 text-[#20B8C0] shrink-0" />
            ) : (
              <Building2 className="h-4 w-4 text-[#20B8C0] shrink-0" />
            )}
            <div className="min-w-0 flex-1">
              {isPlatformAdmin ? (
                <>
                  <div className="text-xs font-medium text-[#F7F8FA] truncate">
                    Platform Control Center
                  </div>
                  <div className="text-[11px] text-slate-300 truncate mt-0.5">
                    System Administrator
                  </div>
                </>
              ) : canSwitchOrg ? (
                <>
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
                  <div className="text-[11px] text-slate-300 truncate mt-0.5 capitalize">
                    {organization ? `${organization.industry} • ${organization.org_type}` : "Personal Workspace"}
                  </div>
                </>
              ) : (
                <>
                  <div className="text-xs font-medium text-[#F7F8FA] truncate">
                    {organization?.name || "My Personal Workspace"}
                  </div>
                  <div className="text-[11px] text-slate-300 truncate mt-0.5 capitalize">
                    {organization ? `${organization.industry} • ${organization.org_type}` : "Private Data"}
                  </div>
                </>
              )}
            </div>
          </div>
        </div>
      </div>

      <nav className="flex-1 px-3 py-4 space-y-5 overflow-y-auto" aria-label="Primary Navigation">
        {navGroups.map((group) => (
          <div key={group.heading} className="space-y-1">
            <div className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-widest text-slate-400">
              {group.heading}
            </div>
            {group.items.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  onClick={onClose}
                  className={({ isActive }) =>
                    `flex items-center gap-3 rounded-xl px-3.5 py-2 text-sm font-medium transition-colors ${
                      isLinkActive(item, isActive)
                        ? "me-nav-active text-white"
                        : "text-slate-300 border border-transparent hover:bg-[#182740] hover:text-white"
                    }`
                  }
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </NavLink>
              );
            })}
          </div>
        ))}
        {isPlatformAdmin && (
          <div className="pt-2 border-t border-white/10">
            <button
              type="button"
              onClick={async () => {
                onClose?.();
                await logout();
              }}
              className="w-full flex items-center gap-3 rounded-xl px-3.5 py-2 text-sm font-medium text-slate-300 hover:bg-[#182740] hover:text-[#F87171] transition-colors"
            >
              <LogOut className="h-4 w-4 shrink-0" />
              <span>Sign Out</span>
            </button>
          </div>
        )}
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
