import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  Bell,
  Calendar,
  ChevronRight,
  HelpCircle,
  LogOut,
  Mail,
  Menu,
  Moon,
  Search,
  Sun,
  UserCheck,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import { searchGlobalWorkspace } from "../services/api";

const ROUTE_LABELS = {
  "/": "Overview",
  "/inbox": "Smart Inbox",
  "/board": "Action Board",
  "/tickets": "Tickets",
  "/incidents": "Incident Radar",
  "/analytics": "Analytics",
  "/feedback": "Send Feedback",
  "/team": "Account & Access",
  "/settings": "Settings",
  "/admin": "Admin Dashboard",
  "/admin/users": "User Management",
  "/admin/analytics": "Platform Analytics",
  "/admin/feedback": "Reviews & Feedback",
  "/admin/system": "System Health & Logs",
  "/admin/settings": "Admin Profile & Settings",
};

const ROLE_LABELS = {
  administrator: "Admin",
  manager: "Manager",
  support_agent: "Support Agent",
  personal_user: "Personal User",
};

function formatWorkspaceDate(tz = "Asia/Kolkata") {
  try {
    return new Intl.DateTimeFormat("en-IN", {
      timeZone: tz,
      day: "2-digit",
      month: "short",
      year: "numeric",
    }).format(new Date());
  } catch {
    return new Date().toLocaleDateString();
  }
}

function getBreadcrumbs(pathname) {
  if (pathname === "/") return [{ label: "Overview", to: "/" }];
  if (pathname.startsWith("/tickets/")) {
    const id = pathname.split("/")[2];
    return [
      { label: "Tickets", to: "/tickets" },
      { label: `Ticket #${id}`, to: pathname },
    ];
  }
  const label = ROUTE_LABELS[pathname] || "Workspace";
  return [{ label, to: pathname }];
}

export function Topbar({ onMenuClick, apiStatus, onCheckHealth }) {
  const [query, setQuery] = useState("");
  const [searchResults, setSearchResults] = useState(null);
  const [searching, setSearching] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const searchRef = useRef(null);
  const { user, organization, logout } = useAuth();
  const { isDark, toggleTheme } = useTheme();
  const crumbs = getBreadcrumbs(location.pathname);
  const tz = organization?.timezone || "Asia/Kolkata";
  const tzLabel = tz === "Asia/Kolkata" ? "IST" : tz;

  useEffect(() => {
    function onKeyDown(e) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        searchRef.current?.focus();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const isAdmin = user?.role === "administrator";
  useEffect(() => {
    if (isAdmin) {
      setSearchResults(null);
      setSearching(false);
      return;
    }
    const trimmed = query.trim();
    if (!trimmed) {
      setSearchResults(null);
      setSearching(false);
      return;
    }
    let active = true;
    setSearching(true);
    const timer = setTimeout(() => {
      searchGlobalWorkspace(trimmed, 5)
        .then((res) => {
          if (active) {
            setSearchResults(res);
            setSearchOpen(true);
          }
        })
        .catch(() => {
          if (active) setSearchResults(null);
        })
        .finally(() => {
          if (active) setSearching(false);
        });
    }, 250);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [query]);

  async function handleLogout() {
    await logout();
    navigate("/login", { replace: true });
  }

  function handleSearchSubmit(e) {
    e.preventDefault();
    setSearchOpen(false);
    const trimmed = query.trim();
    if (isAdmin) {
      navigate(trimmed ? `/admin/users?q=${encodeURIComponent(trimmed)}` : "/admin/users");
      return;
    }
    if (trimmed) {
      navigate(`/inbox?q=${encodeURIComponent(trimmed)}`);
    } else {
      navigate("/inbox");
    }
  }

  return (
    <>
      <header className="sticky top-0 z-30 bg-[#101B2D] text-[#F7F8FA] border-b border-white/10 px-4 sm:px-6 py-3">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0 flex-1">
            <button
              type="button"
              onClick={onMenuClick}
              aria-label="Open navigation menu"
              className="lg:hidden rounded-lg border border-white/15 bg-[#182740] p-2 text-[#F7F8FA] hover:border-[#20B8C0]"
            >
              <Menu className="h-5 w-5" />
            </button>

            <div className="flex lg:hidden items-center gap-2 shrink-0">
              <div className="h-8 w-8 rounded-lg bg-[#20B8C0] flex items-center justify-center text-[#101B2D] shadow-sm">
                <Mail className="h-4 w-4" />
              </div>
              <span className="font-semibold text-[#F7F8FA]">MailPilot</span>
            </div>

            <form onSubmit={handleSearchSubmit} className="hidden sm:flex items-center flex-1 max-w-md relative">
              <label htmlFor="global-search" className="sr-only">
                Search emails and tickets
              </label>
              <div className="relative w-full">
                <Search className="h-4 w-4 text-slate-300 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  ref={searchRef}
                  id="global-search"
                  type="search"
                  value={query}
                  onFocus={() => query.trim() && setSearchOpen(true)}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder={
                    isAdmin
                      ? "Search registered users by name or email..."
                      : "Search emails, tickets, order IDs..."
                  }
                  className="w-full rounded-xl border border-white/15 bg-[#182740] pl-9 pr-14 py-1.5 text-sm text-[#F7F8FA] placeholder:text-slate-300 focus:bg-[#101B2D] focus:border-[#20B8C0] focus:outline-none transition-colors"
                />
                <kbd className="pointer-events-none hidden md:inline-flex items-center gap-0.5 rounded-md border border-white/15 bg-[#101B2D] px-1.5 py-0.5 text-[10px] font-medium text-slate-300 absolute right-2 top-1/2 -translate-y-1/2">
                  ⌘K
                </kbd>
              </div>
              {searchOpen && query.trim() && (
                <div className="absolute left-0 right-0 top-full mt-2 rounded-xl border border-line bg-surface text-ink shadow-xl z-50 p-3 space-y-2.5 max-h-96 overflow-y-auto">
                  <div className="flex items-center justify-between text-[11px] text-ink-muted">
                    <span>{searching ? "Searching workspace..." : `Results for "${query.trim()}"`}</span>
                    <button
                      type="button"
                      onClick={() => setSearchOpen(false)}
                      className="text-xs text-ink-muted hover:text-ink"
                    >
                      Close
                    </button>
                  </div>
                  {!searching && searchResults && (
                    <>
                      {searchResults.tickets?.length > 0 && (
                        <div className="space-y-1">
                          <div className="text-[10px] font-semibold uppercase tracking-wider text-ink-muted">
                            Support Tickets ({searchResults.tickets.length})
                          </div>
                          {searchResults.tickets.map((t) => (
                            <button
                              key={`t-${t.id}`}
                              type="button"
                              onClick={() => {
                                setSearchOpen(false);
                                navigate(`/tickets/${t.id}`);
                              }}
                              className="w-full text-left rounded-lg px-2.5 py-1.5 hover:bg-canvas transition-colors text-xs"
                            >
                              <div className="font-semibold text-[#0E7C82]">
                                {t.ticket_number} · {t.subject}
                              </div>
                              <div className="text-[11px] text-ink-muted truncate">
                                {t.customer_email} {t.order_id ? `· ${t.order_id}` : ""}
                              </div>
                            </button>
                          ))}
                        </div>
                      )}
                      {searchResults.emails?.length > 0 && (
                        <div className="space-y-1">
                          <div className="text-[10px] font-semibold uppercase tracking-wider text-ink-muted">
                            Emails ({searchResults.emails.length})
                          </div>
                          {searchResults.emails.map((em) => (
                            <button
                              key={`e-${em.id}`}
                              type="button"
                              onClick={() => {
                                setSearchOpen(false);
                                navigate(`/inbox?q=${encodeURIComponent(em.subject)}`);
                              }}
                              className="w-full text-left rounded-lg px-2.5 py-1.5 hover:bg-canvas transition-colors text-xs"
                            >
                              <div className="font-medium text-ink truncate">{em.subject}</div>
                              <div className="text-[11px] text-ink-muted truncate">
                                {em.sender_email} · {em.email_category || em.urgency}
                              </div>
                            </button>
                          ))}
                        </div>
                      )}
                      {!searchResults.tickets?.length && !searchResults.emails?.length && (
                        <div className="py-2 text-xs text-ink-muted text-center">
                          No matching emails or tickets found.
                        </div>
                      )}
                    </>
                  )}
                </div>
              )}
            </form>

            <nav aria-label="Breadcrumb" className="hidden xl:flex items-center gap-1.5 text-xs text-slate-300 shrink-0">
              <Link to="/" className="hover:text-white font-medium">
                MailPilot
              </Link>
              {crumbs.map((c) => (
                <span key={c.to} className="inline-flex items-center gap-1.5">
                  <ChevronRight className="h-3.5 w-3.5 text-slate-400" />
                  <Link to={c.to} className="text-[#20B8C0] font-semibold">
                    {c.label}
                  </Link>
                </span>
              ))}
            </nav>
          </div>

          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            <div className="hidden md:flex items-center gap-1.5 rounded-lg border border-white/15 bg-[#182740] px-2.5 py-1.5 text-xs font-medium text-[#F7F8FA] tabular-nums">
              <Calendar className="h-3.5 w-3.5 text-[#20B8C0]" />
              <span>{formatWorkspaceDate(tz)} ({tzLabel})</span>
            </div>

            <button
              type="button"
              onClick={toggleTheme}
              aria-label={isDark ? "Switch to light mode" : "Switch to dark mode"}
              title={isDark ? "Switch to Light Mode" : "Switch to Dark Mode"}
              className="rounded-lg border border-white/15 bg-[#182740] p-2 text-slate-200 hover:border-[#20B8C0] hover:text-white transition-colors"
            >
              {isDark ? <Sun className="h-4 w-4 text-[#20B8C0]" /> : <Moon className="h-4 w-4" />}
            </button>

            <button
              type="button"
              onClick={() => setHelpOpen(true)}
              aria-label="Open quick help"
              className="rounded-lg border border-white/15 bg-[#182740] p-2 text-slate-200 hover:border-[#20B8C0] hover:text-white transition-colors"
            >
              <HelpCircle className="h-4 w-4" />
            </button>

            <div className="relative">
              <button
                type="button"
                onClick={() => setNotifOpen((prev) => !prev)}
                aria-label="Toggle notifications"
                aria-expanded={notifOpen}
                className="relative rounded-lg border border-white/15 bg-[#182740] p-2 text-slate-200 hover:border-[#20B8C0] hover:text-white transition-colors"
              >
                <Bell className="h-4 w-4" />
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-72 rounded-xl border border-line bg-surface p-4 text-ink shadow-lg z-40">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                      System Status
                    </span>
                    <button
                      type="button"
                      onClick={onCheckHealth}
                      className="text-xs font-medium text-ice hover:text-[#20B8C0]"
                    >
                      Refresh
                    </button>
                  </div>
                  <p className="mt-2 text-xs text-ink-muted">
                    {apiStatus?.status === "ok"
                      ? `Backend online (${apiStatus.timezone}). Visit Overview or Action Board for active SLA deadlines.`
                      : "Backend is currently unreachable. Start FastAPI and click Refresh."}
                  </p>
                </div>
              )}
            </div>

            <div className="flex items-center gap-2 rounded-lg border border-white/15 bg-[#182740] px-2.5 py-1">
              <div className="h-6 w-6 rounded-full bg-[#20B8C0] flex items-center justify-center text-[#101B2D] shrink-0">
                <UserCheck className="h-3.5 w-3.5" />
              </div>
              <div className="hidden sm:block leading-tight">
                <div className="text-xs font-medium text-[#F7F8FA] truncate max-w-[120px]">
                  {user?.full_name || "Workspace User"}
                </div>
                <div className="text-[10px] text-slate-300">
                  {ROLE_LABELS[user?.role] || user?.role || "Member"}
                </div>
              </div>
              <button
                type="button"
                onClick={handleLogout}
                aria-label="Sign out"
                title="Sign out"
                className="ml-1 rounded p-1 text-slate-300 hover:text-[#F87171] hover:bg-white/10 transition-colors"
              >
                <LogOut className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>
      </header>

      {helpOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#101B2D]/55 backdrop-blur-sm p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="help-dialog-title"
        >
          <div className="w-full max-w-md rounded-xl bg-surface border border-line shadow-xl p-6 space-y-3">
            <div className="flex items-center justify-between">
              <h2 id="help-dialog-title" className="text-base font-semibold text-ink">
                MailPilot Quick Guide
              </h2>
              <button
                type="button"
                onClick={() => setHelpOpen(false)}
                aria-label="Close help"
                className="rounded p-1 text-ink-muted hover:text-ink"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <ul className="text-xs text-ink-muted space-y-2 list-disc pl-4">
              <li>
                <strong className="text-ink">Smart Inbox:</strong> Paste emails, upload CSV/JSON, or load the synthetic sample dataset.
              </li>
              <li>
                <strong className="text-ink">Action Board:</strong> Move tickets across New, Draft Ready, Ticket Created, and Resolved lanes.
              </li>
              <li>
                <strong className="text-ink">Ticket Details:</strong> Inspect extracted identifiers, full email history, SLA countdowns, and editable reply drafts.
              </li>
            </ul>
          </div>
        </div>
      )}
    </>
  );
}
