import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  ExternalLink,
  RefreshCw,
  ShieldAlert,
  Users,
  XCircle,
} from "lucide-react";
import { EmptyState, ErrorState, LoadingState, PageHeader } from "../components/Feedback";
import { CategoryBadge, PriorityBadge } from "../components/PriorityBadge";
import { fetchIncidents, scanIncidents, updateIncidentStatus } from "../services/api";

const STATUS_BADGES = {
  suspected: {
    label: "Suspected (Unconfirmed)",
    classes: "bg-gold-soft text-gold-ink border-gold/40",
  },
  under_review: {
    label: "Under Review",
    classes: "bg-[#20B8C0]/15 text-[#0E7C82] border-[#20B8C0]/40",
  },
  confirmed: {
    label: "Confirmed Outage",
    classes: "bg-terracotta-soft text-terracotta-ink border-terracotta/40",
  },
  resolved: {
    label: "Resolved",
    classes: "bg-sage text-forest-ink border-forest/35",
  },
  rejected: {
    label: "Dismissed / Rejected",
    classes: "bg-surface-muted text-ink-muted border-line",
  },
};

export default function IncidentRadar({ onNotify }) {
  const [incidents, setIncidents] = useState([]);
  const [statusFilter, setStatusFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [scanning, setScanning] = useState(false);
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState("");
  const [reasons, setReasons] = useState({});

  const loadIncidents = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const rows = await fetchIncidents(statusFilter);
      setIncidents(rows);
    } catch (err) {
      setError(err.message || "Failed to load incident clusters.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    loadIncidents();
  }, [loadIncidents]);

  async function handleScan() {
    setScanning(true);
    try {
      const res = await scanIncidents();
      setIncidents(res.incidents || []);
      onNotify?.({
        type: "success",
        title: "Pulse scan complete",
        message: `${res.active_incidents} active cluster(s) identified across distinct customers.`,
      });
    } catch (err) {
      onNotify?.({ type: "error", title: "Scan failed", message: err.message });
    } finally {
      setScanning(false);
    }
  }

  async function handleStatusAction(incidentId, nextStatus) {
    setBusyId(incidentId);
    try {
      const updated = await updateIncidentStatus(
        incidentId,
        nextStatus,
        reasons[incidentId] || null
      );
      setIncidents((prev) =>
        prev.map((item) => (item.id === incidentId ? updated : item))
      );
      onNotify?.({
        type: "success",
        title: "Incident updated",
        message: `Incident #${incidentId} marked as ${nextStatus.replace("_", " ")}.`,
      });
    } catch (err) {
      onNotify?.({ type: "error", title: "Update failed", message: err.message });
    } finally {
      setBusyId(null);
    }
  }

  const activeCount = incidents.filter((i) =>
    ["suspected", "under_review", "confirmed"].includes(i.status)
  ).length;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Incident Radar (MailPilot Pulse)"
        subtitle="Clusters recurring complaints when 3+ distinct customers report similar issues within 1 hour — without merging customer tickets."
        actions={
          <>
            <select
              aria-label="Filter incidents by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-lg border border-white/15 bg-[#182740] px-3 py-2 text-sm text-[#F7F8FA] focus:border-[#20B8C0] focus:outline-none"
            >
              <option value="all">All Statuses</option>
              <option value="suspected">Suspected</option>
              <option value="under_review">Under Review</option>
              <option value="confirmed">Confirmed</option>
              <option value="resolved">Resolved</option>
              <option value="rejected">Rejected</option>
            </select>

            <button
              type="button"
              disabled={scanning}
              onClick={handleScan}
              className="inline-flex items-center gap-2 rounded-lg me-primary-glow disabled:opacity-60 px-4 py-2 text-sm font-medium text-white transition-all"
            >
              <RefreshCw className={`h-4 w-4 ${scanning ? "animate-spin" : ""}`} />
              <span>{scanning ? "Scanning..." : "Scan for Outages"}</span>
            </button>
          </>
        }
      />

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="me-card rounded-xl p-4">
          <div className="text-xs font-medium text-ink-muted">Active Clusters</div>
          <div className="mt-1 text-2xl font-bold text-ink tabular-nums">{activeCount}</div>
          <div className="text-xs text-ink-muted mt-0.5">Suspected, Under Review, or Confirmed</div>
        </div>
        <div className="me-card rounded-xl p-4">
          <div className="text-xs font-medium text-ink-muted">Total Detected</div>
          <div className="mt-1 text-2xl font-bold text-ink tabular-nums">{incidents.length}</div>
          <div className="text-xs text-ink-muted mt-0.5">Derived from persisted workspace tickets</div>
        </div>
        <div className="me-card rounded-xl p-4">
          <div className="text-xs font-medium text-ink-muted">Detection Rule</div>
          <div className="mt-1 text-sm font-semibold text-ink">3+ Distinct Customers / 1h</div>
          <div className="text-xs text-ink-muted mt-0.5">Repeat emails from 1 sender never inflate count</div>
        </div>
      </div>

      {loading && <LoadingState message="Analyzing complaint clusters..." rows={4} />}

      {!loading && error && (
        <ErrorState title="Unable to load Incident Radar" message={error} onRetry={loadIncidents} />
      )}

      {!loading && !error && incidents.length === 0 && (
        <EmptyState
          icon={Activity}
          title="No cross-customer outage clusters detected"
          description="MailPilot Pulse monitors incoming support tickets and flags an incident cluster whenever 3 or more distinct customers report a matching problem within one hour."
          action={
            <button
              type="button"
              onClick={handleScan}
              disabled={scanning}
              className="inline-flex items-center gap-2 rounded-lg me-primary-glow px-4 py-2 text-sm font-medium text-white"
            >
              <RefreshCw className="h-4 w-4" />
              <span>Run Pulse Scan</span>
            </button>
          }
        />
      )}

      {!loading && !error && incidents.length > 0 && (
        <div className="space-y-4">
          {incidents.map((inc) => {
            const st = STATUS_BADGES[inc.status] || STATUS_BADGES.suspected;
            const isBusy = busyId === inc.id;
            return (
              <article key={inc.id} className="me-card rounded-xl p-5 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-mono text-ink-muted">PULSE-{inc.id}</span>
                      <span
                        className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${st.classes}`}
                      >
                        <ShieldAlert className="h-3.5 w-3.5" />
                        <span>{st.label}</span>
                      </span>
                      <PriorityBadge urgency={inc.severity} />
                    </div>
                    <h2 className="text-base font-semibold text-ink">{inc.title}</h2>
                    <p className="text-sm text-ink-muted">{inc.summary}</p>
                  </div>

                  <div className="flex flex-col items-end gap-1 text-xs text-ink-muted tabular-nums shrink-0">
                    <span className="inline-flex items-center gap-1.5 font-semibold text-ink">
                      <Users className="h-3.5 w-3.5 text-[#20B8C0]" />
                      {inc.affected_customer_count} distinct customer
                      {inc.affected_customer_count === 1 ? "" : "s"}
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3 w-3" />
                      First: {inc.first_detected_at_ist} IST
                    </span>
                    <span>Latest: {inc.latest_detected_at_ist} IST</span>
                  </div>
                </div>

                {inc.common_keywords?.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="text-[11px] font-semibold uppercase tracking-wide text-ink-muted mr-1">
                      Common Signals:
                    </span>
                    {inc.common_keywords.map((kw) => (
                      <span
                        key={kw}
                        className="rounded-md border border-line bg-canvas px-2 py-0.5 text-xs font-medium text-ink"
                      >
                        {kw}
                      </span>
                    ))}
                  </div>
                )}

                {inc.related_tickets?.length > 0 && (
                  <div className="rounded-xl border border-line bg-canvas p-3.5 space-y-2">
                    <div className="text-xs font-semibold text-ink">
                      Supporting Independent Customer Tickets ({inc.related_tickets.length})
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                      {inc.related_tickets.map((t) => (
                        <Link
                          key={t.id}
                          to={`/tickets/${t.id}`}
                          className="flex items-center justify-between gap-2 rounded-lg border border-line bg-surface px-3 py-2 text-xs hover:border-[#20B8C0] transition-colors"
                        >
                          <div className="min-w-0">
                            <div className="font-semibold text-ink truncate">
                              {t.ticket_number} · {t.subject}
                            </div>
                            <div className="text-[11px] text-ink-muted truncate">
                              {t.customer_email} · {t.created_at_ist} IST
                            </div>
                          </div>
                          <div className="flex items-center gap-1.5 shrink-0">
                            <CategoryBadge category={t.category} />
                            <ExternalLink className="h-3.5 w-3.5 text-ink-muted" />
                          </div>
                        </Link>
                      ))}
                    </div>
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-line">
                  <input
                    type="text"
                    value={reasons[inc.id] || ""}
                    onChange={(e) =>
                      setReasons((prev) => ({ ...prev, [inc.id]: e.target.value }))
                    }
                    placeholder="Optional audit note / triage reason..."
                    className="flex-1 min-w-[220px] rounded-lg border border-line bg-canvas px-3 py-1.5 text-xs text-ink placeholder:text-ink-muted focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
                  />
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      disabled={isBusy || inc.status === "under_review"}
                      onClick={() => handleStatusAction(inc.id, "under_review")}
                      className="rounded-lg border border-line bg-surface hover:bg-surface-muted disabled:opacity-50 px-3 py-1.5 text-xs font-medium text-ink"
                    >
                      Mark Under Review
                    </button>
                    <button
                      type="button"
                      disabled={isBusy || inc.status === "confirmed"}
                      onClick={() => handleStatusAction(inc.id, "confirmed")}
                      className="inline-flex items-center gap-1 rounded-lg bg-[#EF4444] hover:bg-[#DC2626] disabled:opacity-50 px-3 py-1.5 text-xs font-medium text-white"
                    >
                      <AlertTriangle className="h-3.5 w-3.5" />
                      <span>Confirm Incident</span>
                    </button>
                    <button
                      type="button"
                      disabled={isBusy || inc.status === "resolved"}
                      onClick={() => handleStatusAction(inc.id, "resolved")}
                      className="inline-flex items-center gap-1 rounded-lg bg-[#20B8C0] hover:bg-[#199BA2] disabled:opacity-50 px-3 py-1.5 text-xs font-medium text-white"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      <span>Resolve</span>
                    </button>
                    <button
                      type="button"
                      disabled={isBusy || inc.status === "rejected"}
                      onClick={() => handleStatusAction(inc.id, "rejected")}
                      className="inline-flex items-center gap-1 rounded-lg border border-line bg-surface hover:bg-surface-muted disabled:opacity-50 px-3 py-1.5 text-xs font-medium text-ink-muted"
                    >
                      <XCircle className="h-3.5 w-3.5" />
                      <span>Reject</span>
                    </button>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
