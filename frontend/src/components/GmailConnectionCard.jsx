import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  Info,
  Loader2,
  Mail,
  RefreshCw,
  Unplug,
} from "lucide-react";
import { ConfirmDialog } from "./Feedback";
import {
  disconnectGmailMailbox,
  fetchGmailAuthUrl,
  fetchGmailStatus,
  syncGmailMailbox,
} from "../services/api";

function formatIST(isoStr) {
  if (!isoStr) return "Never synced yet";
  try {
    return new Intl.DateTimeFormat("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    }).format(new Date(isoStr));
  } catch {
    return isoStr;
  }
}

export function GmailConnectionCard({ onNotify, onSynced }) {
  const [statusData, setStatusData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [connecting, setConnecting] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [disconnecting, setDisconnecting] = useState(false);
  const [confirmDisconnectOpen, setConfirmDisconnectOpen] = useState(false);
  const [showSetupGuide, setShowSetupGuide] = useState(false);
  const [lastSyncResult, setLastSyncResult] = useState(null);

  const loadStatus = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchGmailStatus();
      setStatusData(data);
    } catch {
      setStatusData(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadStatus();
  }, [loadStatus]);

  async function handleConnectGmail() {
    setConnecting(true);
    try {
      const res = await fetchGmailAuthUrl();
      if (res?.auth_url) {
        window.location.assign(res.auth_url);
      }
    } catch (err) {
      setShowSetupGuide(true);
      onNotify?.({
        type: "error",
        title: "Gmail OAuth configuration needed",
        message:
          err.message ||
          "Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend/.env to connect Gmail.",
      });
    } finally {
      setConnecting(false);
    }
  }

  async function handleSyncNow(forceFull = false) {
    setSyncing(true);
    setLastSyncResult(null);
    try {
      const res = await syncGmailMailbox({ max_messages: 25, force_full: forceFull });
      setLastSyncResult(res);
      await loadStatus();
      await onSynced?.();
      onNotify?.({
        type: "success",
        title: "Gmail sync completed",
        message: res.message,
      });
    } catch (err) {
      await loadStatus();
      onNotify?.({
        type: "error",
        title: "Gmail sync failed",
        message: err.message || "Could not synchronize Gmail messages.",
      });
    } finally {
      setSyncing(false);
    }
  }

  async function handleDisconnect() {
    setConfirmDisconnectOpen(false);
    setDisconnecting(true);
    try {
      const res = await disconnectGmailMailbox();
      setLastSyncResult(null);
      await loadStatus();
      onNotify?.({
        type: "success",
        title: "Gmail disconnected",
        message: res.message,
      });
    } catch (err) {
      onNotify?.({
        type: "error",
        title: "Disconnect failed",
        message: err.message || "Unable to disconnect Gmail.",
      });
    } finally {
      setDisconnecting(false);
    }
  }

  const isConnected = statusData?.status === "connected";
  const isRevoked = statusData?.status === "revoked";
  const oauthConfigured = Boolean(statusData?.oauth_configured);

  return (
    <section className="me-card rounded-xl p-5 space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-start gap-3">
          <div className="h-10 w-10 rounded-xl bg-[#101B2D] text-[#20B8C0] flex items-center justify-center shrink-0">
            <Mail className="h-5 w-5" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-semibold text-ink">Gmail Integration (OAuth 2.0)</h2>
              {loading ? (
                <span className="text-xs text-ink-muted">Checking...</span>
              ) : isConnected ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-[#20B8C0]/15 border border-[#20B8C0]/40 px-2.5 py-0.5 text-xs font-medium text-[#0E7C82]">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  <span>Connected</span>
                </span>
              ) : isRevoked ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-terracotta-soft border border-terracotta/40 px-2.5 py-0.5 text-xs font-medium text-terracotta-ink">
                  <AlertTriangle className="h-3.5 w-3.5" />
                  <span>Authorization Expired / Revoked</span>
                </span>
              ) : (
                <span className="rounded-full bg-surface-muted border border-line px-2.5 py-0.5 text-xs font-medium text-ink-muted">
                  Not Connected
                </span>
              )}
            </div>
            <p className="mt-1 text-xs text-ink-muted">
              {isConnected
                ? `Connected to ${statusData.google_email || "Gmail"} · Last synced: ${formatIST(
                    statusData.last_synced_at
                  )}${statusData.history_id ? ` · History #${statusData.history_id}` : ""}`
                : "Authorize read/reply scopes for your personal Gmail mailbox or continue using Paste / CSV / JSON / Sample Inbox offline."}
            </p>
            {statusData?.last_error && (
              <p className="mt-1 text-xs text-terracotta-ink">{statusData.last_error}</p>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!isConnected && (
            <button
              type="button"
              onClick={handleConnectGmail}
              disabled={loading || connecting}
              className="inline-flex items-center gap-2 rounded-lg me-primary-glow px-4 py-2 text-xs font-medium text-white disabled:opacity-60 transition-all"
            >
              {connecting ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <ExternalLink className="h-3.5 w-3.5" />
              )}
              <span>{isRevoked ? "Reconnect Gmail" : "Connect Gmail"}</span>
            </button>
          )}

          {isConnected && (
            <>
              <button
                type="button"
                onClick={() => handleSyncNow(false)}
                disabled={syncing || disconnecting}
                className="inline-flex items-center gap-2 rounded-lg me-primary-glow px-4 py-2 text-xs font-medium text-white disabled:opacity-60 transition-all"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} />
                <span>{syncing ? "Syncing..." : "Sync Now"}</span>
              </button>
              <button
                type="button"
                onClick={() => setConfirmDisconnectOpen(true)}
                disabled={syncing || disconnecting}
                className="inline-flex items-center gap-1.5 rounded-lg border border-terracotta/40 bg-terracotta-soft px-3.5 py-2 text-xs font-medium text-terracotta-ink hover:bg-terracotta/20 disabled:opacity-60 transition-colors"
              >
                <Unplug className="h-3.5 w-3.5" />
                <span>Disconnect</span>
              </button>
            </>
          )}

          {!oauthConfigured && (
            <button
              type="button"
              onClick={() => setShowSetupGuide((prev) => !prev)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-canvas px-3 py-2 text-xs font-medium text-ink hover:border-[#20B8C0] transition-colors"
            >
              <Info className="h-3.5 w-3.5 text-[#20B8C0]" />
              <span>{showSetupGuide ? "Hide OAuth Setup" : "OAuth Setup Info"}</span>
            </button>
          )}
        </div>
      </div>

      {(!oauthConfigured && showSetupGuide) && (
        <div className="rounded-xl border border-gold/40 bg-gold-soft px-4 py-3 text-xs text-gold-ink space-y-1.5">
          <div className="font-semibold">
            Google OAuth Credentials Required for Live Gmail Sync
          </div>
          <p>
            Missing environment variables:{" "}
            <span className="font-mono font-semibold">
              {(statusData?.missing_env_vars || ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"]).join(", ")}
            </span>
          </p>
          <p>
            Configure a Google Cloud OAuth 2.0 Web Client with redirect URI{" "}
            <span className="font-mono">{statusData?.redirect_uri || "http://127.0.0.1:8000/api/gmail/callback"}</span>{" "}
            in <span className="font-mono">backend/.env</span>, then restart FastAPI and click Connect Gmail.
          </p>
        </div>
      )}

      {lastSyncResult && (
        <div className="rounded-xl border border-[#20B8C0]/40 bg-[#20B8C0]/10 px-4 py-2.5 text-xs text-ink flex flex-wrap items-center justify-between gap-2">
          <span>{lastSyncResult.message}</span>
          <span className="font-mono text-[11px] text-ink-muted">
            mode: {lastSyncResult.sync_mode}
          </span>
        </div>
      )}

      <ConfirmDialog
        open={confirmDisconnectOpen}
        title="Disconnect Gmail Account?"
        description="This will revoke Gmail OAuth access and remove stored encrypted tokens. Emails and support tickets already synced into MailPilot will remain preserved."
        confirmLabel="Disconnect Gmail"
        destructive
        onConfirm={handleDisconnect}
        onCancel={() => setConfirmDisconnectOpen(false)}
      />
    </section>
  );
}
