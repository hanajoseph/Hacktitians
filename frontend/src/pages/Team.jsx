import { useCallback, useEffect, useState } from "react";
import { Building2, RefreshCw, Shield, ShieldCheck, UserCheck, Users } from "lucide-react";
import { ErrorState, LoadingState, PageHeader } from "../components/Feedback";
import { useAuth } from "../context/AuthContext";
import { fetchTeamUsers } from "../services/api";

const ROLE_STYLES = {
  administrator: {
    label: "Administrator",
    badge: "bg-ink text-surface",
    summary: "Manage settings, team roster, organization profile, and all tickets.",
  },
  manager: {
    label: "Manager",
    badge: "bg-gold-soft text-gold-ink border border-gold/40",
    summary: "Monitor SLA escalations, inspect team roster, and manage queue load.",
  },
  support_agent: {
    label: "Support Agent",
    badge: "bg-sage text-ice border border-[#20B8C0]/35",
    summary: "Process emails, draft replies, update statuses, and resolve tickets.",
  },
};

export default function Team() {
  const { user, organization } = useAuth();
  const canViewDirectory = user?.role === "administrator" || user?.role === "manager";
  const [members, setMembers] = useState([]);
  const [loading, setLoading] = useState(canViewDirectory);
  const [error, setError] = useState("");

  const loadMembers = useCallback(async () => {
    if (!canViewDirectory) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const data = await fetchTeamUsers();
      setMembers(Array.isArray(data) ? data : []);
    } catch (err) {
      setError(err.message || "Could not load organization team roster.");
    } finally {
      setLoading(false);
    }
  }, [canViewDirectory]);

  useEffect(() => {
    loadMembers();
  }, [loadMembers]);

  const roleMeta = ROLE_STYLES[user?.role] || ROLE_STYLES.support_agent;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Team & Roles"
        subtitle={`Workspace members and backend-enforced permissions for ${organization?.name || "this organization"}.`}
        actions={
          canViewDirectory ? (
            <button
              type="button"
              onClick={loadMembers}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-lg border border-white/15 bg-[#182740] px-3.5 py-2 text-sm font-medium text-[#F7F8FA] hover:border-[#20B8C0] disabled:opacity-60 transition-colors"
            >
              <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              <span>Refresh Team</span>
            </button>
          ) : null
        }
      />

      {/* Active Workspace & Role Card */}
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
              Organization Workspace
            </div>
            <div className="mt-1 text-base font-semibold text-ink">
              {organization?.name || "MailPilot Demo Ops"}
            </div>
            <p className="mt-1 text-xs text-ink-muted capitalize">
              {organization?.industry} • {organization?.org_type}
            </p>
            <p className="mt-2 text-xs text-ink">
              Timezone: <span className="font-medium">{organization?.timezone || "Asia/Kolkata"}</span>
              {organization?.size ? ` • Team size: ${organization.size}` : ""}
            </p>
          </div>
        </div>
      </section>

      {!canViewDirectory && (
        <section className="rounded-xl border border-line bg-surface p-6 shadow-sm flex items-start gap-3">
          <Shield className="h-5 w-5 text-gold-ink shrink-0 mt-0.5" />
          <div>
            <h2 className="text-sm font-semibold text-ink">
              Team Directory Restricted to Managers & Administrators
            </h2>
            <p className="mt-1 text-xs text-ink-muted leading-relaxed">
              You are signed in as a <strong className="text-ink">Support Agent</strong>. Backend
              role enforcement limits full roster visibility and SLA configuration changes to
              Manager and Administrator accounts. You can still process Smart Inbox emails, work
              on Action Board tickets, draft replies, and resolve cases.
            </p>
          </div>
        </section>
      )}

      {canViewDirectory && loading && (
        <LoadingState message="Loading workspace team roster..." rows={3} />
      )}

      {canViewDirectory && !loading && error && (
        <ErrorState title="Unable to load team roster" message={error} onRetry={loadMembers} />
      )}

      {canViewDirectory && !loading && !error && (
        <section className="me-card rounded-xl overflow-hidden">
          <div className="px-5 py-4 border-b border-line flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Users className="h-4 w-4 text-[#20B8C0]" />
              <h2 className="text-sm font-semibold text-ink">
                Organization Members ({members.length})
              </h2>
            </div>
            <span className="inline-flex items-center gap-1.5 text-xs text-ice font-medium">
              <ShieldCheck className="h-3.5 w-3.5 text-[#20B8C0]" />
              RBAC Enforced
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-line bg-surface-muted/70 text-xs uppercase text-ink-muted">
                  <th className="py-2.5 px-4">Member</th>
                  <th className="py-2.5 px-4">Email</th>
                  <th className="py-2.5 px-4">Role</th>
                  <th className="py-2.5 px-4">Permissions</th>
                  <th className="py-2.5 px-4">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/70">
                {members.map((member) => {
                  const meta = ROLE_STYLES[member.role] || ROLE_STYLES.support_agent;
                  return (
                    <tr key={member.id} className="hover:bg-surface-muted/30 transition-colors">
                      <td className="py-3 px-4 font-medium text-ink">
                        {member.full_name}
                        {member.id === user?.id ? (
                          <span className="ml-2 text-[11px] font-normal text-ink-muted">
                            (You)
                          </span>
                        ) : null}
                      </td>
                      <td className="py-3 px-4 text-xs font-mono text-ink-muted">
                        {member.email}
                      </td>
                      <td className="py-3 px-4">
                        <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${meta.badge}`}>
                          {meta.label}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-xs text-ink-muted max-w-xs">
                        {meta.summary}
                      </td>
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
