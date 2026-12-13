import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { RefreshCw, Search, ShieldCheck, UserCheck, UserX, X } from "lucide-react";
import { ErrorState, LoadingState, PageHeader } from "../components/Feedback";
import {
  fetchAdminUserDetail,
  fetchAdminUsers,
  updateAdminUserStatus,
} from "../services/api";

export default function AdminUsers({ onNotify }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [q, setQ] = useState(searchParams.get("q") || "");
  const [statusFilter, setStatusFilter] = useState(searchParams.get("status") || "all");
  const [industryFilter, setIndustryFilter] = useState("all");
  const [sortBy, setSortBy] = useState("newest");

  const [selectedDetail, setSelectedDetail] = useState(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [busyId, setBusyId] = useState(null);

  useEffect(() => {
    const s = searchParams.get("status");
    if (s) setStatusFilter(s);
    const qUrl = searchParams.get("q");
    if (qUrl !== null) setQ(qUrl);
  }, [searchParams]);

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const rows = await fetchAdminUsers({
        q,
        status: statusFilter,
        industry: industryFilter,
        sort_by: sortBy,
      });
      setUsers(Array.isArray(rows) ? rows : []);
    } catch (err) {
      setError(err.message || "Failed to load user management list.");
    } finally {
      setLoading(false);
    }
  }, [industryFilter, q, sortBy, statusFilter]);

  useEffect(() => {
    loadUsers();
  }, [loadUsers]);

  async function handleInspectUser(userId) {
    setLoadingDetail(true);
    try {
      const detail = await fetchAdminUserDetail(userId);
      setSelectedDetail(detail);
    } catch (err) {
      onNotify?.({ type: "error", title: "Could not load profile", message: err.message });
    } finally {
      setLoadingDetail(false);
    }
  }

  async function handleToggleActive(row) {
    setBusyId(row.id);
    try {
      const res = await updateAdminUserStatus(row.id, {
        is_active: !row.is_active,
        reason: `Status updated via Admin User Management`,
      });
      setUsers((prev) =>
        prev.map((u) =>
          u.id === row.id
            ? {
                ...u,
                is_active: res.is_active,
                account_status: res.is_active ? "active" : "inactive",
                active_sessions: res.is_active ? u.active_sessions : 0,
              }
            : u
        )
      );
      if (selectedDetail?.user?.id === row.id) {
        handleInspectUser(row.id);
      }
      onNotify?.({
        type: "success",
        title: res.is_active ? "Account activated" : "Account deactivated",
        message: `${row.email} is now ${res.is_active ? "active" : "inactive"}.`,
      });
    } catch (err) {
      onNotify?.({ type: "error", title: "Action failed", message: err.message });
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Admin User Management"
        subtitle="Inspect registered accounts, last login timestamps, Gmail connection status, and activate/deactivate access without reading private email bodies."
        actions={
          <button
            type="button"
            onClick={loadUsers}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg me-primary-glow px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            <span>Refresh Users</span>
          </button>
        }
      />

      {/* Search, Filter & Sort Toolbar */}
      <div className="me-card rounded-xl p-4 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="h-4 w-4 text-ink-muted absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search by full name, email, or role..."
            className="w-full rounded-lg border border-line bg-canvas pl-9 pr-3 py-2 text-sm text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
          />
        </div>

        <select
          aria-label="Filter by account status"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setSearchParams(e.target.value === "all" ? {} : { status: e.target.value });
          }}
          className="rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink"
        >
          <option value="all">All Statuses</option>
          <option value="active">Active Only</option>
          <option value="inactive">Inactive Only</option>
        </select>

        <select
          aria-label="Filter by industry"
          value={industryFilter}
          onChange={(e) => setIndustryFilter(e.target.value)}
          className="rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink"
        >
          <option value="all">All Industries</option>
          <option value="personal">Personal</option>
          <option value="ecommerce">E-Commerce</option>
          <option value="healthcare">Healthcare</option>
          <option value="education">Education</option>
          <option value="it">IT &amp; Software</option>
          <option value="corporate">Corporate</option>
          <option value="other">Other</option>
        </select>

        <select
          aria-label="Sort users"
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value)}
          className="rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink"
        >
          <option value="newest">Newest Registered</option>
          <option value="oldest">Oldest Registered</option>
          <option value="last_login">Recent Login</option>
          <option value="name_az">Name A–Z</option>
        </select>
      </div>

      {loading && <LoadingState message="Loading user accounts..." rows={4} />}
      {!loading && error && <ErrorState title="Could not load users" message={error} onRetry={loadUsers} />}

      {!loading && !error && (
        <section className="me-card rounded-xl overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-line bg-surface-muted/70 text-[11px] uppercase text-ink-muted">
                  <th className="py-3 px-3">ID</th>
                  <th className="py-3 px-3">Full Name</th>
                  <th className="py-3 px-3">Email</th>
                  <th className="py-3 px-3">Industry</th>
                  <th className="py-3 px-3">Role</th>
                  <th className="py-3 px-3">Registered (IST)</th>
                  <th className="py-3 px-3">Last Login (IST)</th>
                  <th className="py-3 px-3">Gmail</th>
                  <th className="py-3 px-3">Status</th>
                  <th className="py-3 px-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {users.map((u) => (
                  <tr key={u.id} className="hover:bg-canvas transition-colors">
                    <td className="py-3 px-3 font-mono text-ink-muted">#{u.id}</td>
                    <td className="py-3 px-3 font-semibold text-ink">{u.full_name}</td>
                    <td className="py-3 px-3 font-mono text-ink-muted">{u.email}</td>
                    <td className="py-3 px-3 capitalize text-ink">{u.industry}</td>
                    <td className="py-3 px-3">
                      <span className="rounded-full bg-surface-muted border border-line px-2 py-0.5 text-[11px] font-medium text-ink">
                        {u.role}
                      </span>
                    </td>
                    <td className="py-3 px-3 tabular-nums text-ink-muted">{u.created_at_ist}</td>
                    <td className="py-3 px-3 tabular-nums text-ink-muted">{u.last_login_at_ist}</td>
                    <td className="py-3 px-3 text-ink-muted">
                      {u.gmail_status === "connected" ? u.gmail_email || "Connected" : u.gmail_status}
                    </td>
                    <td className="py-3 px-3">
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                          u.is_active
                            ? "bg-sage text-forest-ink border-forest/35"
                            : "bg-terracotta-soft text-terracotta-ink border-terracotta/35"
                        }`}
                      >
                        {u.is_active ? "Active" : "Inactive"}
                      </span>
                    </td>
                    <td className="py-3 px-3 text-right whitespace-nowrap space-x-1.5">
                      <button
                        type="button"
                        onClick={() => handleInspectUser(u.id)}
                        className="rounded border border-line bg-surface hover:border-[#20B8C0] px-2.5 py-1 text-[11px] font-medium text-ink"
                      >
                        Profile &amp; Activity
                      </button>
                      {u.role !== "administrator" && (
                        <button
                          type="button"
                          disabled={busyId === u.id}
                          onClick={() => handleToggleActive(u)}
                          className={`inline-flex items-center gap-1 rounded px-2.5 py-1 text-[11px] font-medium ${
                            u.is_active
                              ? "border border-terracotta/40 bg-terracotta-soft text-terracotta-ink"
                              : "bg-[#20B8C0] text-white"
                          }`}
                        >
                          {u.is_active ? <UserX className="h-3 w-3" /> : <UserCheck className="h-3 w-3" />}
                          <span>{u.is_active ? "Deactivate" : "Activate"}</span>
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {(selectedDetail || loadingDetail) && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#101B2D]/60 p-4">
          <div className="w-full max-w-2xl rounded-xl bg-surface border border-line shadow-xl p-6 space-y-4 max-h-[85vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-5 w-5 text-[#20B8C0]" />
                <h2 className="text-base font-semibold text-ink">
                  User Profile &amp; Account History
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setSelectedDetail(null)}
                className="rounded p-1 text-ink-muted hover:text-ink"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {loadingDetail ? (
              <LoadingState message="Loading account details..." rows={3} />
            ) : (
              selectedDetail && (
                <>
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
                    <div className="rounded-lg border border-line bg-canvas p-2.5">
                      <div className="text-ink-muted">Name &amp; Email</div>
                      <div className="font-semibold text-ink">{selectedDetail.user.full_name}</div>
                      <div className="text-ink-muted truncate">{selectedDetail.user.email}</div>
                    </div>
                    <div className="rounded-lg border border-line bg-canvas p-2.5">
                      <div className="text-ink-muted">Workspace &amp; Counts</div>
                      <div className="font-semibold text-ink">{selectedDetail.user.organization_name}</div>
                      <div className="text-ink-muted">
                        {selectedDetail.user.email_count} emails · {selectedDetail.user.ticket_count} tickets
                      </div>
                    </div>
                    <div className="rounded-lg border border-line bg-canvas p-2.5">
                      <div className="text-ink-muted">Gmail &amp; Sessions</div>
                      <div className="font-semibold text-ink">{selectedDetail.user.gmail_status}</div>
                      <div className="text-ink-muted">
                        {selectedDetail.user.active_sessions} active session(s)
                      </div>
                    </div>
                  </div>

                  <div className="space-y-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
                      Recent Account Activity (Privacy-Safe)
                    </h3>
                    {selectedDetail.activities?.length ? (
                      <ul className="space-y-1.5 text-xs">
                        {selectedDetail.activities.map((a) => (
                          <li key={a.id} className="rounded border border-line bg-canvas px-3 py-1.5 flex justify-between gap-2">
                            <span className="text-ink">{a.description}</span>
                            <span className="text-[11px] text-ink-muted shrink-0">{a.created_at_ist}</span>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-xs text-ink-muted">No recorded account events yet.</p>
                    )}
                  </div>
                </>
              )
            )}
          </div>
        </div>
      )}
    </div>
  );
}
