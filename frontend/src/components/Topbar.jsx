import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Bell, Calendar, Mail, Menu, Search, UserCheck } from "lucide-react";

function formatISTDate() {
  try {
    return new Intl.DateTimeFormat("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "short",
      year: "numeric",
    }).format(new Date());
  } catch {
    return new Date().toLocaleDateString();
  }
}

export function Topbar({ onMenuClick, apiStatus, onCheckHealth }) {
  const [query, setQuery] = useState("");
  const [notifOpen, setNotifOpen] = useState(false);
  const navigate = useNavigate();

  function handleSearchSubmit(e) {
    e.preventDefault();
    const trimmed = query.trim();
    if (trimmed) {
      navigate(`/inbox?q=${encodeURIComponent(trimmed)}`);
    } else {
      navigate("/inbox");
    }
  }

  return (
    <header className="sticky top-0 z-30 bg-white/95 backdrop-blur border-b border-slate-200 px-4 sm:px-6 py-3">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0 flex-1">
          <button
            type="button"
            onClick={onMenuClick}
            aria-label="Open navigation menu"
            className="lg:hidden rounded-lg border border-slate-200 p-2 text-slate-700 hover:bg-slate-100"
          >
            <Menu className="h-5 w-5" />
          </button>

          <div className="flex lg:hidden items-center gap-2 shrink-0">
            <div className="h-8 w-8 rounded-lg bg-gradient-to-br from-cyan-400 to-teal-500 flex items-center justify-center text-slate-950">
              <Mail className="h-4 w-4" />
            </div>
            <span className="font-semibold text-slate-900">MailPilot</span>
          </div>

          <form onSubmit={handleSearchSubmit} className="hidden sm:flex items-center flex-1 max-w-md">
            <label htmlFor="global-search" className="sr-only">
              Search emails and tickets
            </label>
            <div className="relative w-full">
              <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                id="global-search"
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search Smart Inbox by sender, subject, or ID..."
                className="w-full rounded-lg border border-slate-200 bg-slate-50 pl-9 pr-3 py-1.5 text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:border-cyan-500 focus:outline-none transition"
              />
            </div>
          </form>
        </div>

        <div className="flex items-center gap-2.5 sm:gap-4 shrink-0">
          <div className="hidden md:flex items-center gap-1.5 rounded-lg bg-slate-100 px-2.5 py-1.5 text-xs font-medium text-slate-700 tabular-nums">
            <Calendar className="h-3.5 w-3.5 text-teal-600" />
            <span>{formatISTDate()} (IST)</span>
          </div>

          <div className="relative">
            <button
              type="button"
              onClick={() => setNotifOpen((prev) => !prev)}
              aria-label="Toggle notifications"
              aria-expanded={notifOpen}
              className="relative rounded-lg border border-slate-200 bg-white p-2 text-slate-700 hover:bg-slate-50 transition"
            >
              <Bell className="h-4 w-4" />
            </button>

            {notifOpen && (
              <div className="absolute right-0 mt-2 w-72 rounded-xl border border-slate-200 bg-white p-4 shadow-lg z-40">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    System Alerts
                  </span>
                  <button
                    type="button"
                    onClick={onCheckHealth}
                    className="text-xs font-medium text-teal-700 hover:text-teal-800"
                  >
                    Refresh
                  </button>
                </div>
                <p className="mt-2 text-xs text-slate-600">
                  {apiStatus?.status === "ok"
                    ? "Backend health check passed. SLA and ticket alerts will appear here once ticket data is connected."
                    : "Backend is currently unreachable. Start the FastAPI server and click Refresh."}
                </p>
              </div>
            )}
          </div>

          <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5">
            <div className="h-6 w-6 rounded-full bg-gradient-to-br from-cyan-500 to-teal-600 flex items-center justify-center text-white">
              <UserCheck className="h-3.5 w-3.5" />
            </div>
            <span className="hidden sm:inline text-xs font-medium text-slate-800">
              Support Ops
            </span>
          </div>
        </div>
      </div>
    </header>
  );
}
