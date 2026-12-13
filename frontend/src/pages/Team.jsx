import { useCallback, useEffect, useState } from "react";
import {
  Building2,
  Database,
  Mail,
  RefreshCw,
  Shield,
  ShieldCheck,
  Ticket,
  UserCheck,
  Users,
} from "lucide-react";
import { ErrorState, LoadingState, PageHeader } from "../components/Feedback";
import { useAuth } from "../context/AuthContext";
import { fetchAdminOverview, fetchTeamUsers } from "../services/api";

const ROLE_STYLES = {
  administrator: {
    label: "Admin",
    badge: "bg-ink text-surface",
    summary: "Platform Administrator: inspect all users, organizations, Gmail statuses, and settings.",
  },
  manager: {
    label: "Manager",
    badge: "bg-gold-soft text-gold-ink border border-gold/40",
    summary: "Monitor SLA escalations, inspect organization members, and manage queue load.",
  },
  support_agent: {
    label: "Support Agent",
    badge: "bg-sage text-ice border border-[#20B8C0]/35",
    summary: "Process emails, draft replies, update statuses, and resolve tickets.",
  },
  personal_user: {
    label: "Personal User",
    badge: "bg-[#20B8C0]/15 text-[#0E7C82] border border-[#20B8C0]/40",
    summary: "Private personal workspace owner: full access to your own emails, tickets, Gmail, and settings.",
  },
};

export default function Team() {
  const { user, organization } = useAuth();
  const isAdmin = user?.role === "administrator" && !organization?.is_personal;
  const canViewTeam = user?.role === "manager" && !organization?.is_personal;
  const canLoadDirectory = isAdmin || canViewTeam;

  const [adminData, setAdminData] = useState(null);
  const [members, setMembers] = useState([]);
  const [loading, setLoading] = useState(canLoadDirectory);
  const [error, setError] = useState("");

  const loadDirectory = useCallback(async () => {
    if (!canLoadDirectory) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      if (isAdmin) {
        const ov = await fetchAdminOverview();
        setAdminData(ov);
        setMembers(Array.isArray(ov?.users) ? ov.users : []);
      } else {
        const data = await fetchTeamUsers();
        setAdminData(null);
        setMembers(Array.isArray(data) ? data : []);
      }
    } catch (err) {
      setError(err.message || "Could not load directory data.");
    } finally {
      setLoading(false);
    }
  }, [canLoadDirectory, isAdmin]);

  useEffect(() => {
    loadDirectory();
  }, [loadDirectory]);

  const roleMeta = ROLE_STYLES[user?.role] || ROLE_STYLES.personal_user;

  return (
    <div className="space-y-6">
      <PageHeader
        title={isAdmin ? "Platform Admin Console" : "Account & Workspace Access"}
        subtitle={
          isAdmin
            ? "Inspect all registered users, personal workspaces, organizations, Gmail connections, and database engine status."
            : `Signed-in account profile and access scope for ${organization?.name || "this workspace"}.`
        }
        actions={
          canLoadDirectory ? (
            <button
              type="button"
              onClick={loadDirectory}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-lg border border-white/15 bg-[#182740] px-3.5 py-2 text-sm font-medium text-[#F7F8FA] hover:border-[#20B8C0] disabled:opacity-60 transition-colors"
            >
              <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              <span>Refresh</span>
            </button>
          ) : null
        }
      />

      {/* Active Signed-in Account & Workspace Card */}
      <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="me-card rounded-xl p-5 flex items-start gap-3.5">
          <div className="h-10 w-10 rounded-lg bg-sage text-ice border border-[#20B8C0]/30 flex items-center justify-center shrink-0">
            <UserCheck className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <div className="text-xs font-medium uppercase tracking-wide text-ink-muted">
              Signed-in Account
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-2">
              <span className="text-base font-semibold text-ink">{user?.full_name}</span>
              <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${roleMeta.badge}`}>
                {roleMeta.label}
              </span>
            </div>
            <p className="mt-1 text-xs text-ink-muted">{user?.email}</p>
            <p className="mt-2 text-xs text-ink">{roleMeta.summary}</p>
          </div>
        </div>

        <div className="me-card rounded-xl p-5 flex items-start gap-3.5">
          <div className="h-10 w-10 rounded-lg bg-ink text-[#20B8C0] flex items-center justify-center shrink-0">
            <Building2 className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <div className="text-xs font-medium uppercase tracking-wide text-ink-muted">
              Workspace Scope
            </div>
            <div className="mt-1 text-base font-semibold text-ink">
              {organization?.name || "MailPilot Workspace"}
            </div>
            <p className="mt-1 text-xs text-ink-muted capitalize">
              {organization?.industry} • {organization?.org_type}
            </p>
            <p className="mt-2 text-xs text-ink">
              Timezone: <span className="font-medium">{organization?.timezone || "Asia/Kolkata"}</span>
              {organization?.is_personal ? " • Isolated Personal Data" : ""}
            </p>
          </div>
        </div>
      </section>

      {!canLoadDirectory && (
        <section className="rounded-xl border border-line bg-surface p-6 shadow-sm flex items-start gap-3">
          <Shield className="h-5 w-5 text-gold-ink shrink-0 mt-0.5" />
          <div>
            <h2 className="text-sm font-semibold text-ink">
              Platform User Directory Restricted to System Administrator
            </h2>
            <p className="mt-1 text-xs text-ink-muted leading-relaxed">
              You are signed in as <strong className="text-ink">{roleMeta.label}</strong>. Your
              emails, tickets, Gmail tokens, and settings remain strictly isolated to your private
              account. To inspect all registered platform users, sign in on the login page using the
              Administrator credentials configured in <span className="font-mono">backend/.env</span>.
            </p>
          </div>
        </section>
      )}

      {canLoadDirectory && loading && (
        <LoadingState message="Loading platform directory..." rows={4} />
      )}

      {canLoadDirectory && !loading && error && (
        <ErrorState title="Unable to load directory" message={error} onRetry={loadDirectory} />
      )}

      {isAdmin && adminData && !loading && !error && (
        <section className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          <div className="me-card rounded-xl p-3.5">
            <div className="flex items-center gap-1.5 text-[11px] text-ink-muted">
              <Database className="h-3.5 w-3.5 text-[#20B8C0]" />
              <span>DB Engine</span>
            </div>
            <div className="mt-1 text-lg font-bold text-ink uppercase">{adminData.database_dialect}</div>
          </div>
          <div className="me-card rounded-xl p-3.5">
            <div className="text-[11px] text-ink-muted">Total Users</div>
            <div className="mt-1 text-lg font-bold text-ink tabular-nums">{adminData.total_users}</div>
          </div>
          <div className="me-card rounded-xl p-3.5">
            <div className="text-[11px] text-ink-muted">Workspaces</div>
            <div className="mt-1 text-lg font-bold text-ink tabular-nums">{adminData.total_organizations}</div>
          </div>
          <div className="me-card rounded-xl p-3.5">
            <div className="flex items-center gap-1 text-[11px] text-ink-muted">
              <Mail className="h-3.5 w-3.5 text-[#20B8C0]" />
              <span>All Emails</span>
            </div>
            <div className="mt-1 text-lg font-bold text-ink tabular-nums">{adminData.total_emails}</div>
          </div>
          <div className="me-card rounded-xl p-3.5">
            <div className="flex items-center gap-1 text-[11px] text-ink-muted">
              <Ticket className="h-3.5 w-3.5 text-[#20B8C0]" />
              <span>All Tickets</span>
            </div>
            <div className="mt-1 text-lg font-bold text-ink tabular-nums">{adminData.total_tickets}</div>
          </div>
          <div className="me-card rounded-xl p-3.5">
            <div className="text-[11px] text-ink-muted">Active Sessions</div>
            <div className="mt-1 text-lg font-bold text-ink tabular-nums">{adminData.active_sessions}</div>
          </div>
        </section>
      )}

      {canLoadDirectory && !loading && !error && (
        <section className="me-card rounded-xl overflow-hidden">
          <div className="px-5 py-4 border-b border-line flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Users className="h-4 w-4 text-[#20B8C0]" />
              <h2 className="text-sm font-semibold text-ink">
                {isAdmin ? `All Registered Users (${members.length})` : `Organization Members (${members.length})`}
              </h2>
            </div>
            <span className="inline-flex items-center gap-1.5 text-xs text-ice font-medium">
              <ShieldCheck className="h-3.5 w-3.5 text-[#20B8C0]" />
              Admin RBAC Enforced
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-line bg-surface-muted/70 text-xs uppercase text-ink-muted">
                  <th className="py-2.5 px-4">User</th>
                  <th className="py-2.5 px-4">Email</th>
                  <th className="py-2.5 px-4">Role</th>
                  {isAdmin && <th className="py-2.5 px-4">Workspace</th>}
                  {isAdmin && <th className="py-2.5 px-4">Emails / Tickets</th>}
                  {isAdmin && <th className="py-2.5 px-4">Gmail</th>}
                  <th className="py-2.5 px-4">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/70">
                {members.map((member) => {
                  const meta = ROLE_STYLES[member.role] || ROLE_STYLES.personal_user;
                  return (
                    <tr key={member.id} className="hover:bg-surface-muted/30 transition-colors">
                      <td className="py-3 px-4 font-medium text-ink">
                        <div>{member.full_name}</div>
                        {member.id === user?.id && (
                          <span className="text-[11px] font-normal text-ink-muted">(You)</span>
                        )}
                      </td>
                      <td className="py-3 px-4 text-xs font-mono text-ink-muted">
                        {member.email}
                      </td>
                      <td className="py-3 px-4">
                        <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${meta.badge}`}>
                          {meta.label}
                        </span>
                      </td>
                      {isAdmin && (
                        <td className="py-3 px-4 text-xs text-ink">
                          <div>{member.organization_name}</div>
                          <div className="text-[11px] text-ink-muted capitalize">{member.industry}</div>
                        </td>
                      )}
                      {isAdmin && (
                        <td className="py-3 px-4 text-xs font-medium text-ink tabular-nums">
                          {member.email_count} / {member.ticket_count}
                        </td>
                      )}
                      {isAdmin && (
                        <td className="py-3 px-4 text-xs text-ink-muted">
                          {member.gmail_status === "connected"
                            ? member.gmail_email || "Connected"
                            : member.gmail_status}
                        </td>
                      )}
                      <td className="py-3 px-4">
                        <span
                          className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                            member.is_active
                              ? "bg-priority-green-soft text-priority-green-ink border-priority-green/35"
                              : "bg-terracotta-soft text-terracotta-ink border-terracotta/35"
                          }`}
                        >
                          {member.is_active ? "Active" : "Inactive"}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
