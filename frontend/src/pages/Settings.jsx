import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  Layers,
  Loader2,
  Plus,
  RefreshCw,
  Save,
  Shield,
  SlidersHorizontal,
  Trash2,
} from "lucide-react";
import { ErrorState, LoadingState, PageHeader } from "../components/Feedback";
import { GmailConnectionCard } from "../components/GmailConnectionCard";
import { useAuth } from "../context/AuthContext";
import {
  applyIndustryProfile,
  changePassword,
  fetchIndustryProfiles,
  fetchSettings,
  fetchUserPreferences,
  updateCurrentOrganization,
  updateCustomConfig,
  updateSettings,
  updateUserPreferences,
} from "../services/api";

export default function Settings({ onNotify }) {
  const { user, organization, refreshAuth } = useAuth();
  const canEdit =
    user?.role === "administrator" ||
    (user?.role === "personal_user" && Boolean(organization?.is_personal));
  const [items, setItems] = useState([]);
  const [threshold, setThreshold] = useState(0.45);
  const [profiles, setProfiles] = useState([]);
  const [selectedIndustry, setSelectedIndustry] = useState(organization?.industry || "ecommerce");
  const [applySlaDefaults, setApplySlaDefaults] = useState(true);
  const [applyingIndustry, setApplyingIndustry] = useState(false);

  const [customCategories, setCustomCategories] = useState([]);
  const [criticalKeywords, setCriticalKeywords] = useState("");
  const [highKeywords, setHighKeywords] = useState("");
  const [routingRules, setRoutingRules] = useState([]);
  const [savingCustom, setSavingCustom] = useState(false);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [savingOrg, setSavingOrg] = useState(false);
  const [savingPrefs, setSavingPrefs] = useState(false);
  const [changingPassword, setChangingPassword] = useState(false);
  const [passwordForm, setPasswordForm] = useState({
    current_password: "",
    new_password: "",
    confirm_new_password: "",
  });
  const [passwordError, setPasswordError] = useState("");
  const [error, setError] = useState("");
  const [formError, setFormError] = useState("");
  const [savedNotice, setSavedNotice] = useState("");
  const [prefForm, setPrefForm] = useState({
    full_name: user?.full_name || "",
    industry: user?.industry || organization?.industry || "personal",
    timezone: organization?.timezone || "Asia/Kolkata",
    auto_create_tickets: true,
    mark_read_on_open: true,
    needs_review_threshold: 65,
  });
  const [orgForm, setOrgForm] = useState({
    name: organization?.name || "",
    industry: organization?.industry || "ecommerce",
    org_type: organization?.org_type || "",
    timezone: organization?.timezone || "Asia/Kolkata",
    size: organization?.size || "11-50",
  });

  useEffect(() => {
    if (organization) {
      setOrgForm({
        name: organization.name || "",
        industry: organization.industry || "ecommerce",
        org_type: organization.org_type || "",
        timezone: organization.timezone || "Asia/Kolkata",
        size: organization.size || "11-50",
      });
      setSelectedIndustry(organization.industry || "ecommerce");
    }
  }, [organization]);

  const loadSettings = useCallback(async () => {
    setLoading(true);
    setError("");
    setFormError("");
    try {
      const [data, profileData, prefsData] = await Promise.all([
        fetchSettings(),
        fetchIndustryProfiles().catch(() => null),
        fetchUserPreferences().catch(() => null),
      ]);
      setItems(data);
      if (data.length > 0 && data[0].thread_similarity_threshold !== undefined) {
        setThreshold(Number(data[0].thread_similarity_threshold));
      }
      if (prefsData) {
        const inner = prefsData.preferences || {};
        setPrefForm({
          full_name: prefsData.full_name || user?.full_name || "",
          industry: prefsData.industry || organization?.industry || "personal",
          timezone: prefsData.timezone || organization?.timezone || "Asia/Kolkata",
          auto_create_tickets:
            inner.auto_create_tickets !== undefined ? Boolean(inner.auto_create_tickets) : true,
          mark_read_on_open:
            inner.mark_read_on_open !== undefined ? Boolean(inner.mark_read_on_open) : true,
          needs_review_threshold:
            inner.needs_review_threshold !== undefined
              ? Number(inner.needs_review_threshold)
              : 65,
        });
      }
      if (profileData) {
        setProfiles(profileData.profiles || []);
        setSelectedIndustry(profileData.active_industry || "ecommerce");
        const cfg = profileData.custom_config || {};
        setCustomCategories(
          (cfg.custom_categories || []).map((c) => ({
            ...c,
            keywordsText: Array.isArray(c.keywords) ? c.keywords.join(", ") : "",
          }))
        );
        setCriticalKeywords((cfg.priority_keywords?.critical || []).join(", "));
        setHighKeywords((cfg.priority_keywords?.high || []).join(", "));
        setRoutingRules(cfg.routing_rules || []);
      }
    } catch (err) {
      setError(err.message || "Failed to load settings.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSettings();
  }, [loadSettings]);

  function handleItemChange(category, field, value) {
    setSavedNotice("");
    setItems((prev) =>
      prev.map((row) =>
        row.category === category ? { ...row, [field]: value } : row
      )
    );
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setFormError("");
    setSavedNotice("");

    const numericThreshold = Number(threshold);
    if (Number.isNaN(numericThreshold) || numericThreshold < 0.1 || numericThreshold > 0.99) {
      setFormError("Thread similarity threshold must be between 0.10 and 0.99.");
      return;
    }

    const payloadItems = [];
    for (const row of items) {
      const slaHours = Number(row.sla_hours);
      const warnMin = Number(row.warning_minutes);
      if (!Number.isInteger(slaHours) || slaHours < 0 || slaHours > 720) {
        setFormError(`${row.label}: SLA hours must be a whole number between 0 and 720.`);
        return;
      }
      if (!Number.isInteger(warnMin) || warnMin < 0 || warnMin > 10080) {
        setFormError(`${row.label}: Warning minutes must be a whole number between 0 and 10080.`);
        return;
      }
      payloadItems.push({
        category: row.category,
        sla_hours: slaHours,
        warning_minutes: warnMin,
        thread_similarity_threshold: numericThreshold,
        auto_escalate: Boolean(row.auto_escalate),
      });
    }

    setSaving(true);
    try {
      const updated = await updateSettings({
        items: payloadItems,
        thread_similarity_threshold: numericThreshold,
      });
      setItems(updated);
      setSavedNotice("Settings saved and active immediately for SLA and threading.");
      onNotify?.({
        type: "success",
        title: "Settings saved",
        message: "SLA deadlines, warning thresholds, and threading rules updated.",
      });
    } catch (err) {
      setFormError(err.message || "Could not save settings.");
      onNotify?.({ type: "error", title: "Save failed", message: err.message });
    } finally {
      setSaving(false);
    }
  }

  async function handleSavePreferences(e) {
    e.preventDefault();
    const thresholdNum = Number(prefForm.needs_review_threshold);
    if (Number.isNaN(thresholdNum) || thresholdNum < 10 || thresholdNum > 99) {
      onNotify?.({
        type: "error",
        title: "Invalid threshold",
        message: "Needs Review threshold must be between 10 and 99.",
      });
      return;
    }
    setSavingPrefs(true);
    try {
      const res = await updateUserPreferences({
        full_name: prefForm.full_name.trim() || undefined,
        industry: prefForm.industry,
        timezone: prefForm.timezone,
        auto_create_tickets: prefForm.auto_create_tickets,
        mark_read_on_open: prefForm.mark_read_on_open,
        needs_review_threshold: thresholdNum,
      });
      await refreshAuth();
      const reevalNote = res?.reevaluation
        ? ` Re-evaluated ${res.reevaluation.reevaluated_count} email(s) (${res.reevaluation.preserved_override_count} manual override(s) preserved).`
        : "";
      onNotify?.({
        type: "success",
        title: "Preferences saved",
        message: "Your personal industry, timezone, and email preferences were updated." + reevalNote,
      });
    } catch (err) {
      onNotify?.({
        type: "error",
        title: "Save failed",
        message: err.message || "Could not update preferences.",
      });
    } finally {
      setSavingPrefs(false);
    }
  }

  async function handleChangePassword(e) {
    e.preventDefault();
    setPasswordError("");
    if (passwordForm.new_password.length < 6) {
      setPasswordError("New password must be at least 6 characters.");
      return;
    }
    if (passwordForm.new_password !== passwordForm.confirm_new_password) {
      setPasswordError("New password and confirmation do not match.");
      return;
    }
    setChangingPassword(true);
    try {
      const res = await changePassword(passwordForm);
      setPasswordForm({
        current_password: "",
        new_password: "",
        confirm_new_password: "",
      });
      onNotify?.({
        type: "success",
        title: "Password changed",
        message: res?.message || "Your password has been updated.",
      });
    } catch (err) {
      setPasswordError(err.message || "Could not update password.");
      onNotify?.({
        type: "error",
        title: "Password change failed",
        message: err.message || "Could not update password.",
      });
    } finally {
      setChangingPassword(false);
    }
  }

  async function handleOrgSave(e) {
    e.preventDefault();
    if (!canEdit) return;
    setSavingOrg(true);
    try {
      await updateCurrentOrganization(orgForm);
      await refreshAuth();
      onNotify?.({
        type: "success",
        title: "Workspace updated",
        message: "Organization profile saved.",
      });
    } catch (err) {
      onNotify?.({
        type: "error",
        title: "Update failed",
        message: err.message || "Could not update organization profile.",
      });
    } finally {
      setSavingOrg(false);
    }
  }

  async function handleApplyIndustry() {
    if (!canEdit) return;
    setApplyingIndustry(true);
    try {
      const res = await applyIndustryProfile({
        industry: selectedIndustry,
        apply_sla_defaults: applySlaDefaults,
      });
      await refreshAuth();
      if (res.settings) {
        setItems(res.settings);
      }
      const reevalNote = res.reevaluation
        ? ` Re-evaluated ${res.reevaluation.reevaluated_count} email(s) (${res.reevaluation.preserved_override_count} manual override(s) preserved).`
        : "";
      onNotify?.({
        type: "success",
        title: "Industry profile applied",
        message:
          (applySlaDefaults
            ? `Switched workspace to ${selectedIndustry} and updated recommended SLA deadlines.`
            : `Switched workspace industry to ${selectedIndustry}.`) + reevalNote,
      });
    } catch (err) {
      onNotify?.({
        type: "error",
        title: "Industry update failed",
        message: err.message || "Could not apply industry profile.",
      });
    } finally {
      setApplyingIndustry(false);
    }
  }

  async function handleSaveCustomConfig(e) {
    e.preventDefault();
    if (!canEdit) return;
    setSavingCustom(true);
    try {
      const splitList = (val) =>
        val
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean);
      const payload = {
        custom_categories: customCategories
          .filter((c) => c.label.trim().length >= 2)
          .map((c) => ({
            label: c.label.trim(),
            baseline_category: c.baseline_category || "general_inquiry",
            keywords: splitList(c.keywordsText || ""),
          })),
        priority_keywords: {
          critical: splitList(criticalKeywords),
          high: splitList(highKeywords),
        },
        routing_rules: routingRules.filter(
          (r) => r.match_category && r.assign_queue.trim()
        ),
      };
      await updateCustomConfig(payload);
      await refreshAuth();
      onNotify?.({
        type: "success",
        title: "Custom rules saved",
        message: "Custom categories, priority triggers, and routing rules updated.",
      });
    } catch (err) {
      onNotify?.({
        type: "error",
        title: "Save failed",
        message: err.message || "Could not save custom rules.",
      });
    } finally {
      setSavingCustom(false);
    }
  }

  const activeProfileSpec = profiles.find((p) => p.key === selectedIndustry);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings"
        subtitle="Configure SLA deadlines, approaching-deadline warning windows, auto-escalation, and follow-up threading threshold."
        actions={
          <button
            type="button"
            onClick={loadSettings}
            disabled={loading || saving}
            className="inline-flex items-center gap-2 rounded-lg border border-white/15 bg-[#182740] px-3.5 py-2 text-sm font-medium text-[#F7F8FA] hover:border-[#20B8C0] disabled:opacity-60 transition-colors"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            <span>Reload</span>
          </button>
        }
      />

      {!canEdit && (
        <div className="rounded-xl border border-gold/40 bg-gold-soft px-4 py-3 text-sm text-gold-ink flex items-center gap-2.5">
          <Shield className="h-4 w-4 shrink-0" />
          <span>
            Read-only access: Only Administrators can modify organization workspace profile, SLA
            deadlines, or threading thresholds (enforced by backend RBAC).
          </span>
        </div>
      )}

      <GmailConnectionCard onNotify={onNotify} />

      <section className="me-card rounded-xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Shield className="h-4 w-4 text-[#20B8C0]" />
            <h2 className="text-base font-semibold text-ink">
              Account Profile &amp; Password Security
            </h2>
          </div>
          <span className="rounded-full bg-surface-muted border border-line px-2.5 py-0.5 text-[11px] font-medium text-ink">
            Account #{user?.id} ·{" "}
            {user?.role === "personal_user"
              ? "Personal User"
              : user?.role === "administrator"
              ? "Admin"
              : user?.role}
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
          <div className="rounded-lg border border-line bg-canvas px-3 py-2">
            <div className="text-ink-muted">Full Name</div>
            <div className="font-semibold text-ink mt-0.5">{user?.full_name || "—"}</div>
          </div>
          <div className="rounded-lg border border-line bg-canvas px-3 py-2">
            <div className="text-ink-muted">Registered Email</div>
            <div className="font-semibold text-ink mt-0.5 break-all">{user?.email || "—"}</div>
          </div>
          <div className="rounded-lg border border-line bg-canvas px-3 py-2">
            <div className="text-ink-muted">Workspace Scope</div>
            <div className="font-semibold text-ink mt-0.5">
              {organization?.is_personal ? "Private Personal Workspace" : organization?.name}
            </div>
          </div>
        </div>

        <form onSubmit={handleChangePassword} className="pt-2 border-t border-line space-y-3">
          <div className="text-xs font-semibold text-ink">Change Password</div>
          {passwordError && (
            <div className="rounded-lg border border-terracotta/35 bg-terracotta-soft px-3 py-2 text-xs text-terracotta-ink">
              {passwordError}
            </div>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <input
              type="password"
              aria-label="Current password"
              placeholder="Current password"
              value={passwordForm.current_password}
              onChange={(e) =>
                setPasswordForm((p) => ({ ...p, current_password: e.target.value }))
              }
              required
              className="rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
            />
            <input
              type="password"
              aria-label="New password"
              placeholder="New password (min 6 chars)"
              value={passwordForm.new_password}
              onChange={(e) =>
                setPasswordForm((p) => ({ ...p, new_password: e.target.value }))
              }
              required
              className="rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
            />
            <input
              type="password"
              aria-label="Confirm new password"
              placeholder="Confirm new password"
              value={passwordForm.confirm_new_password}
              onChange={(e) =>
                setPasswordForm((p) => ({ ...p, confirm_new_password: e.target.value }))
              }
              required
              className="rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
            />
          </div>
          <div className="flex justify-end">
            <button
              type="submit"
              disabled={changingPassword}
              className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface hover:bg-surface-muted disabled:opacity-60 px-3.5 py-2 text-xs font-medium text-ink transition-colors"
            >
              {changingPassword ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Save className="h-3.5 w-3.5 text-[#20B8C0]" />
              )}
              <span>{changingPassword ? "Updating..." : "Update Password"}</span>
            </button>
          </div>
        </form>
      </section>

      <form
        onSubmit={handleSavePreferences}
        className="me-card rounded-xl p-5 space-y-4"
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <SlidersHorizontal className="h-4 w-4 text-[#20B8C0]" />
            <h2 className="text-base font-semibold text-ink">
              Personal Account &amp; Email Intelligence Preferences
            </h2>
          </div>
          <span className="text-xs text-ink-muted">{user?.email}</span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
          <div>
            <label htmlFor="pref-fullname" className="block text-xs font-medium text-ink mb-1">
              Display Name
            </label>
            <input
              id="pref-fullname"
              type="text"
              value={prefForm.full_name}
              onChange={(e) => setPrefForm((p) => ({ ...p, full_name: e.target.value }))}
              className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
              required
            />
          </div>
          <div>
            <label htmlFor="pref-industry" className="block text-xs font-medium text-ink mb-1">
              Industry Profile
            </label>
            <select
              id="pref-industry"
              value={prefForm.industry}
              onChange={(e) => setPrefForm((p) => ({ ...p, industry: e.target.value }))}
              className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
            >
              <option value="personal">Personal</option>
              <option value="corporate">Industrial / Corporate</option>
              <option value="ecommerce">E-Commerce</option>
              <option value="healthcare">Healthcare</option>
              <option value="education">Education</option>
              <option value="it">IT &amp; Software</option>
              <option value="custom">Custom</option>
              <option value="other">Other</option>
            </select>
          </div>
          <div>
            <label htmlFor="pref-timezone" className="block text-xs font-medium text-ink mb-1">
              Display Timezone
            </label>
            <select
              id="pref-timezone"
              value={prefForm.timezone}
              onChange={(e) => setPrefForm((p) => ({ ...p, timezone: e.target.value }))}
              className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
            >
              <option value="Asia/Kolkata">Asia/Kolkata</option>
              <option value="UTC">UTC</option>
              <option value="America/New_York">America/New_York</option>
              <option value="Europe/London">Europe/London</option>
              <option value="Asia/Singapore">Asia/Singapore</option>
            </select>
          </div>
          <div>
            <label htmlFor="pref-review-threshold" className="block text-xs font-medium text-ink mb-1">
              Needs Review Threshold (%)
            </label>
            <input
              id="pref-review-threshold"
              type="number"
              min="10"
              max="99"
              step="1"
              value={prefForm.needs_review_threshold}
              onChange={(e) =>
                setPrefForm((p) => ({ ...p, needs_review_threshold: e.target.value }))
              }
              className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink tabular-nums focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-4 pt-1">
          <div className="flex flex-wrap items-center gap-5 text-xs text-ink">
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={prefForm.auto_create_tickets}
                onChange={(e) =>
                  setPrefForm((p) => ({ ...p, auto_create_tickets: e.target.checked }))
                }
                className="h-4 w-4 rounded border-line accent-[#20B8C0]"
              />
              <span>Automatically create support tickets for customer issues</span>
            </label>
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={prefForm.mark_read_on_open}
                onChange={(e) =>
                  setPrefForm((p) => ({ ...p, mark_read_on_open: e.target.checked }))
                }
                className="h-4 w-4 rounded border-line accent-[#20B8C0]"
              />
              <span>Automatically mark email as read when opened</span>
            </label>
          </div>

          <button
            type="submit"
            disabled={savingPrefs}
            className="inline-flex items-center gap-2 rounded-lg me-primary-glow px-4 py-2 text-xs font-medium text-white disabled:opacity-60 transition-all"
          >
            {savingPrefs ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Save className="h-3.5 w-3.5" />
            )}
            <span>{savingPrefs ? "Saving..." : "Save My Preferences"}</span>
          </button>
        </div>
      </form>

      {organization && (
        <form
          onSubmit={handleOrgSave}
          className="me-card rounded-xl p-5 space-y-4"
        >
          <div className="flex items-center gap-2">
            <Building2 className="h-4 w-4 text-[#20B8C0]" />
            <h2 className="text-base font-semibold text-ink">Organization Workspace Profile</h2>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
            <div>
              <label htmlFor="settings-org-name" className="block text-xs font-medium text-ink mb-1">
                Organization Name
              </label>
              <input
                id="settings-org-name"
                type="text"
                disabled={!canEdit}
                value={orgForm.name}
                onChange={(e) => setOrgForm((p) => ({ ...p, name: e.target.value }))}
                className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink disabled:bg-surface-muted/50 focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
                required
              />
            </div>
            <div>
              <label htmlFor="settings-org-industry" className="block text-xs font-medium text-ink mb-1">
                Industry
              </label>
              <select
                id="settings-org-industry"
                disabled={!canEdit}
                value={orgForm.industry}
                onChange={(e) => setOrgForm((p) => ({ ...p, industry: e.target.value }))}
                className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink disabled:bg-surface-muted/50 focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
              >
                <option value="personal">Personal</option>
                <option value="corporate">Industrial / Corporate</option>
                <option value="ecommerce">E-Commerce</option>
                <option value="healthcare">Healthcare</option>
                <option value="education">Education</option>
                <option value="it">IT &amp; Software</option>
                <option value="custom">Custom</option>
                <option value="other">Other</option>
              </select>
            </div>
            <div>
              <label htmlFor="settings-org-type" className="block text-xs font-medium text-ink mb-1">
                Organization Type
              </label>
              <input
                id="settings-org-type"
                type="text"
                disabled={!canEdit}
                value={orgForm.org_type}
                onChange={(e) => setOrgForm((p) => ({ ...p, org_type: e.target.value }))}
                className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink disabled:bg-surface-muted/50 focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="settings-org-tz" className="block text-xs font-medium text-ink mb-1">
                Default Timezone
              </label>
              <select
                id="settings-org-tz"
                disabled={!canEdit}
                value={orgForm.timezone}
                onChange={(e) => setOrgForm((p) => ({ ...p, timezone: e.target.value }))}
                className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink disabled:bg-surface-muted/50 focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
              >
                <option value="Asia/Kolkata">Asia/Kolkata</option>
                <option value="UTC">UTC</option>
                <option value="America/New_York">America/New_York</option>
                <option value="Europe/London">Europe/London</option>
                <option value="Asia/Singapore">Asia/Singapore</option>
              </select>
            </div>
          </div>
          {canEdit && (
            <div className="flex justify-end">
              <button
                type="submit"
                disabled={savingOrg}
                className="inline-flex items-center gap-2 rounded-lg border border-line bg-surface-muted/60 hover:bg-surface-muted px-4 py-2 text-xs font-medium text-ink disabled:opacity-60 transition-colors"
              >
                {savingOrg ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
                <span>{savingOrg ? "Saving..." : "Save Workspace Profile"}</span>
              </button>
            </div>
          )}
        </form>
      )}

      {loading && <LoadingState message="Loading SLA & threading policies..." rows={5} />}

      {!loading && error && (
        <ErrorState title="Could not load Settings" message={error} onRetry={loadSettings} />
      )}

      {!loading && !error && (
        <form onSubmit={handleSubmit} className="space-y-6">
          <section className="me-card rounded-xl p-5 space-y-4">
            <div>
              <h2 className="text-base font-semibold text-ink">
                Context-Aware Threading Threshold
              </h2>
              <p className="mt-1 text-xs text-ink-muted">
                Controls how strongly two emails from the <strong className="text-ink">same customer</strong> must match
                before merging as a follow-up instead of opening a new ticket. Different customers
                never merge regardless of this value.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-4">
              <div className="w-44">
                <label
                  htmlFor="similarity-threshold"
                  className="block text-xs font-medium text-ink mb-1"
                >
                  Similarity Threshold (0.10 – 0.99)
                </label>
                <input
                  id="similarity-threshold"
                  type="number"
                  step="0.05"
                  min="0.10"
                  max="0.99"
                  disabled={!canEdit}
                  value={threshold}
                  onChange={(e) => {
                    setSavedNotice("");
                    setThreshold(e.target.value);
                  }}
                  className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink tabular-nums disabled:bg-surface-muted/50 focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
                />
              </div>
              <p className="text-xs text-ink-muted max-w-md">
                Default is <strong className="text-ink">0.45</strong>. Raise toward 0.75 for stricter matching or lower
                toward 0.35 for looser paraphrased follow-ups.
              </p>
            </div>
          </section>

          <section className="me-card rounded-xl p-5 space-y-4">
            <div>
              <h2 className="text-base font-semibold text-ink">
                SLA Deadlines &amp; Escalation Rules
              </h2>
              <p className="mt-1 text-xs text-ink-muted">
                Set target resolution hours, how many minutes before the deadline a ticket becomes{" "}
                <em>Approaching Deadline</em>, and whether approaching/overdue tickets escalate
                automatically. Set 0 hours for no active SLA.
              </p>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-line bg-surface-muted/60 text-xs uppercase text-ink-muted">
                    <th className="py-2 px-3">Policy Category</th>
                    <th className="py-2 px-3">SLA Hours</th>
                    <th className="py-2 px-3">Warning Window (min)</th>
                    <th className="py-2 px-3">Auto-Escalate</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line/70">
                  {items.map((row) => (
                    <tr key={row.category}>
                      <td className="py-3 px-3">
                        <div className="font-medium text-ink">{row.label}</div>
                        <div className="text-xs text-ink-muted">{row.category}</div>
                      </td>
                      <td className="py-3 px-3">
                          <input
                          type="number"
                          min="0"
                          max="720"
                          disabled={!canEdit}
                          aria-label={`SLA hours for ${row.label}`}
                          value={row.sla_hours}
                          onChange={(e) =>
                            handleItemChange(row.category, "sla_hours", Number(e.target.value))
                          }
                          className="w-24 rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-sm text-ink tabular-nums disabled:bg-surface-muted/50 focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
                        />
                      </td>
                      <td className="py-3 px-3">
                        <input
                          type="number"
                          min="0"
                          max="10080"
                          disabled={!canEdit}
                          aria-label={`Warning minutes for ${row.label}`}
                          value={row.warning_minutes}
                          onChange={(e) =>
                            handleItemChange(
                              row.category,
                              "warning_minutes",
                              Number(e.target.value)
                            )
                          }
                          className="w-28 rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-sm text-ink tabular-nums disabled:bg-surface-muted/50 focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
                        />
                      </td>
                      <td className="py-3 px-3">
                        <label className="inline-flex items-center gap-2 text-xs text-ink">
                          <input
                            type="checkbox"
                            disabled={!canEdit}
                            checked={Boolean(row.auto_escalate)}
                            onChange={(e) =>
                              handleItemChange(row.category, "auto_escalate", e.target.checked)
                            }
                            className="h-4 w-4 rounded border-line text-forest focus:ring-forest disabled:opacity-60"
                          />
                          <span>Enabled</span>
                        </label>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {formError && (
            <div className="rounded-lg border border-terracotta/40 bg-terracotta-soft px-4 py-3 text-sm text-terracotta-ink flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 text-terracotta" />
              <span>{formError}</span>
            </div>
          )}

          {savedNotice && (
            <div className="rounded-lg border border-[#20B8C0]/35 bg-sage px-4 py-3 text-sm text-ice flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-[#20B8C0]" />
              <span>{savedNotice}</span>
            </div>
          )}

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={!canEdit || saving}
              className="inline-flex items-center gap-2 rounded-lg me-primary-glow disabled:opacity-50 px-5 py-2.5 text-sm font-medium text-white transition-all"
            >
              {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
              <span>{saving ? "Saving..." : "Save Settings"}</span>
            </button>
          </div>
        </form>
      )}

      {!loading && !error && profiles.length > 0 && (
        <section className="me-card rounded-xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Layers className="h-4 w-4 text-[#20B8C0]" />
              <div>
                <h2 className="text-base font-semibold text-ink">
                  Industry Profile &amp; Preset Templates
                </h2>
                <p className="text-xs text-ink-muted">
                  Configure domain terminology, extraction fields, and recommended SLAs while preserving all four PS01 baseline categories.
                </p>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {profiles.map((prof) => {
              const selected = selectedIndustry === prof.key;
              return (
                <button
                  key={prof.key}
                  type="button"
                  disabled={!canEdit}
                  onClick={() => setSelectedIndustry(prof.key)}
                  className={`text-left rounded-xl border p-3.5 transition-all disabled:opacity-75 ${
                    selected
                      ? "me-selected"
                      : "border-line bg-canvas hover:border-[#20B8C0]/50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-ink">{prof.label}</span>
                    {selected && (
                      <span className="rounded-full bg-[#20B8C0] px-2 py-0.5 text-[10px] font-medium text-white">
                        Selected
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-xs text-ink-muted">{prof.description}</p>
                </button>
              );
            })}
          </div>

          {activeProfileSpec && (
            <div className="rounded-lg border border-line bg-canvas p-3.5 text-xs space-y-2">
              <div>
                <strong className="text-ink">Domain Categories Mapped to PS01:</strong>{" "}
                <span className="text-ink-muted">
                  {activeProfileSpec.domain_categories.map((c) => c.label).join(" • ")}
                </span>
              </div>
              <div>
                <strong className="text-ink">Auto-Extracted Fields:</strong>{" "}
                <span className="text-ink-muted">
                  {activeProfileSpec.extraction_fields.map((f) => f.label).join(" • ")}
                </span>
              </div>
            </div>
          )}

          {canEdit && (
            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <label className="inline-flex items-center gap-2 text-xs text-ink">
                <input
                  type="checkbox"
                  checked={applySlaDefaults}
                  onChange={(e) => setApplySlaDefaults(e.target.checked)}
                  className="h-4 w-4 rounded border-line accent-forest"
                />
                <span>Also apply recommended SLA deadlines for {selectedIndustry}</span>
              </label>
              <button
                type="button"
                disabled={applyingIndustry}
                onClick={handleApplyIndustry}
                className="inline-flex items-center gap-2 rounded-lg me-primary-glow disabled:opacity-60 px-4 py-2 text-xs font-medium text-white transition-all"
              >
                {applyingIndustry ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
                <span>{applyingIndustry ? "Applying..." : "Apply Industry Profile"}</span>
              </button>
            </div>
          )}
        </section>
      )}

      {!loading && !error && (
        <form
          onSubmit={handleSaveCustomConfig}
          className="me-card rounded-xl p-5 space-y-5"
        >
          <div>
            <h2 className="text-base font-semibold text-ink">
              Custom Rules, Priority Triggers &amp; Routing
            </h2>
            <p className="mt-1 text-xs text-ink-muted">
              Define organization-specific keywords that assist classification, boost ticket urgency, or log target team queues on incoming emails.
            </p>
          </div>

          {/* Priority keywords */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label htmlFor="critical-kw" className="block text-xs font-medium text-ink mb-1">
                Custom Critical Urgency Keywords (comma-separated)
              </label>
              <input
                id="critical-kw"
                type="text"
                disabled={!canEdit}
                value={criticalKeywords}
                onChange={(e) => setCriticalKeywords(e.target.value)}
                placeholder="e.g. sev-0, code blue, platinum tier"
                className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink disabled:bg-surface-muted/50 focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="high-kw" className="block text-xs font-medium text-ink mb-1">
                Custom High Urgency Keywords (comma-separated)
              </label>
              <input
                id="high-kw"
                type="text"
                disabled={!canEdit}
                value={highKeywords}
                onChange={(e) => setHighKeywords(e.target.value)}
                placeholder="e.g. sla breach, vip escalation"
                className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink disabled:bg-surface-muted/50 focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
              />
            </div>
          </div>

          {/* Custom categories */}
          <div className="space-y-2.5 border-t border-line pt-4">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-ink">Custom Classification Rules</span>
              {canEdit && (
                <button
                  type="button"
                  onClick={() =>
                    setCustomCategories((prev) => [
                      ...prev,
                      { label: "", baseline_category: "general_inquiry", keywordsText: "" },
                    ])
                  }
                  className="inline-flex items-center gap-1 rounded-lg border border-line px-2.5 py-1 text-xs font-medium text-ink hover:bg-surface-muted"
                >
                  <Plus className="h-3.5 w-3.5" />
                  <span>Add Rule</span>
                </button>
              )}
            </div>
            {customCategories.map((cat, idx) => (
              <div key={idx} className="grid grid-cols-1 sm:grid-cols-12 gap-2 items-center">
                <input
                  type="text"
                  disabled={!canEdit}
                  value={cat.label}
                  onChange={(e) =>
                    setCustomCategories((prev) =>
                      prev.map((row, i) => (i === idx ? { ...row, label: e.target.value } : row))
                    )
                  }
                  placeholder="Rule label (e.g. VIP Outage)"
                  className="sm:col-span-4 rounded-lg border border-line bg-canvas px-3 py-1.5 text-xs text-ink"
                />
                <select
                  disabled={!canEdit}
                  value={cat.baseline_category}
                  onChange={(e) =>
                    setCustomCategories((prev) =>
                      prev.map((row, i) =>
                        i === idx ? { ...row, baseline_category: e.target.value } : row
                      )
                    )
                  }
                  className="sm:col-span-3 rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-ink"
                >
                  <option value="bug_report">Maps to: Bug Report</option>
                  <option value="refund_request">Maps to: Refund Request</option>
                  <option value="general_inquiry">Maps to: General Inquiry</option>
                  <option value="spam">Maps to: Spam</option>
                </select>
                <input
                  type="text"
                  disabled={!canEdit}
                  value={cat.keywordsText || ""}
                  onChange={(e) =>
                    setCustomCategories((prev) =>
                      prev.map((row, i) =>
                        i === idx ? { ...row, keywordsText: e.target.value } : row
                      )
                    )
                  }
                  placeholder="Keywords (comma-separated)"
                  className="sm:col-span-4 rounded-lg border border-line bg-canvas px-3 py-1.5 text-xs text-ink"
                />
                {canEdit && (
                  <button
                    type="button"
                    aria-label="Remove custom rule"
                    onClick={() =>
                      setCustomCategories((prev) => prev.filter((_, i) => i !== idx))
                    }
                    className="sm:col-span-1 inline-flex justify-center rounded p-1.5 text-terracotta-ink hover:bg-terracotta-soft"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            ))}
          </div>

          {/* Routing rules */}
          <div className="space-y-2.5 border-t border-line pt-4">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-ink">Queue Routing Rules</span>
              {canEdit && (
                <button
                  type="button"
                  onClick={() =>
                    setRoutingRules((prev) => [
                      ...prev,
                      { match_category: "bug_report", match_urgency: "critical", assign_queue: "" },
                    ])
                  }
                  className="inline-flex items-center gap-1 rounded-lg border border-line px-2.5 py-1 text-xs font-medium text-ink hover:bg-surface-muted"
                >
                  <Plus className="h-3.5 w-3.5" />
                  <span>Add Routing</span>
                </button>
              )}
            </div>
            {routingRules.map((rule, idx) => (
              <div key={idx} className="grid grid-cols-1 sm:grid-cols-12 gap-2 items-center">
                <select
                  disabled={!canEdit}
                  value={rule.match_category}
                  onChange={(e) =>
                    setRoutingRules((prev) =>
                      prev.map((r, i) => (i === idx ? { ...r, match_category: e.target.value } : r))
                    )
                  }
                  className="sm:col-span-4 rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-ink"
                >
                  <option value="bug_report">Category: Bug Report</option>
                  <option value="refund_request">Category: Refund Request</option>
                  <option value="general_inquiry">Category: General Inquiry</option>
                </select>
                <select
                  disabled={!canEdit}
                  value={rule.match_urgency}
                  onChange={(e) =>
                    setRoutingRules((prev) =>
                      prev.map((r, i) => (i === idx ? { ...r, match_urgency: e.target.value } : r))
                    )
                  }
                  className="sm:col-span-3 rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-ink"
                >
                  <option value="any">Urgency: Any</option>
                  <option value="critical">Urgency: Critical</option>
                  <option value="high">Urgency: High</option>
                  <option value="medium">Urgency: Medium</option>
                </select>
                <input
                  type="text"
                  disabled={!canEdit}
                  value={rule.assign_queue}
                  onChange={(e) =>
                    setRoutingRules((prev) =>
                      prev.map((r, i) => (i === idx ? { ...r, assign_queue: e.target.value } : r))
                    )
                  }
                  placeholder="Target Queue (e.g. Tier-2 Billing)"
                  className="sm:col-span-4 rounded-lg border border-line bg-canvas px-3 py-1.5 text-xs text-ink"
                />
                {canEdit && (
                  <button
                    type="button"
                    aria-label="Remove routing rule"
                    onClick={() =>
                      setRoutingRules((prev) => prev.filter((_, i) => i !== idx))
                    }
                    className="sm:col-span-1 inline-flex justify-center rounded p-1.5 text-terracotta-ink hover:bg-terracotta-soft"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            ))}
          </div>

          {canEdit && (
            <div className="flex justify-end">
              <button
                type="submit"
                disabled={savingCustom}
                className="inline-flex items-center gap-2 rounded-lg me-primary-glow disabled:opacity-50 px-4 py-2 text-xs font-medium text-white transition-all"
              >
                {savingCustom ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
                <span>{savingCustom ? "Saving Rules..." : "Save Custom Rules"}</span>
              </button>
            </div>
          )}
        </form>
      )}
    </div>
  );
}
