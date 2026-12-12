import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Loader2, RefreshCw, Save } from "lucide-react";
import { ErrorState, LoadingState, PageHeader } from "../components/Feedback";
import { fetchSettings, updateSettings } from "../services/api";

export default function Settings({ onNotify }) {
  const [items, setItems] = useState([]);
  const [threshold, setThreshold] = useState(0.45);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [formError, setFormError] = useState("");
  const [savedNotice, setSavedNotice] = useState("");

  const loadSettings = useCallback(async () => {
    setLoading(true);
    setError("");
    setFormError("");
    try {
      const data = await fetchSettings();
      setItems(data);
      if (data.length > 0 && data[0].thread_similarity_threshold !== undefined) {
        setThreshold(Number(data[0].thread_similarity_threshold));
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
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60 transition"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            <span>Reload</span>
          </button>
        }
      />

      {loading && <LoadingState message="Loading SLA & threading policies..." rows={5} />}

      {!loading && error && (
        <ErrorState title="Could not load Settings" message={error} onRetry={loadSettings} />
      )}

      {!loading && !error && (
        <form onSubmit={handleSubmit} className="space-y-6">
          <section className="rounded-xl bg-white border border-slate-200 shadow-sm p-5 space-y-4">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Context-Aware Threading Threshold
              </h2>
              <p className="mt-1 text-xs text-slate-600">
                Controls how strongly two emails from the <strong>same customer</strong> must match
                before merging as a follow-up instead of opening a new ticket. Different customers
                never merge regardless of this value.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-4">
              <div className="w-44">
                <label
                  htmlFor="similarity-threshold"
                  className="block text-xs font-medium text-slate-700 mb-1"
                >
                  Similarity Threshold (0.10 – 0.99)
                </label>
                <input
                  id="similarity-threshold"
                  type="number"
                  step="0.05"
                  min="0.10"
                  max="0.99"
                  value={threshold}
                  onChange={(e) => {
                    setSavedNotice("");
                    setThreshold(e.target.value);
                  }}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm tabular-nums focus:border-cyan-500 focus:outline-none"
                />
              </div>
              <p className="text-xs text-slate-500 max-w-md">
                Default is <strong>0.45</strong>. Raise toward 0.75 for stricter matching or lower
                toward 0.35 for looser paraphrased follow-ups.
              </p>
            </div>
          </section>

          <section className="rounded-xl bg-white border border-slate-200 shadow-sm p-5 space-y-4">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                SLA Deadlines &amp; Escalation Rules
              </h2>
              <p className="mt-1 text-xs text-slate-600">
                Set target resolution hours, how many minutes before the deadline a ticket becomes{" "}
                <em>Approaching Deadline</em>, and whether approaching/overdue tickets escalate
                automatically. Set 0 hours for no active SLA.
              </p>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                    <th className="py-2 pr-4">Policy Category</th>
                    <th className="py-2 px-3">SLA Hours</th>
                    <th className="py-2 px-3">Warning Window (min)</th>
                    <th className="py-2 px-3">Auto-Escalate</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {items.map((row) => (
                    <tr key={row.category}>
                      <td className="py-3 pr-4">
                        <div className="font-medium text-slate-900">{row.label}</div>
                        <div className="text-xs text-slate-500">{row.category}</div>
                      </td>
                      <td className="py-3 px-3">
                        <input
                          type="number"
                          min="0"
                          max="720"
                          aria-label={`SLA hours for ${row.label}`}
                          value={row.sla_hours}
                          onChange={(e) =>
                            handleItemChange(row.category, "sla_hours", Number(e.target.value))
                          }
                          className="w-24 rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm tabular-nums focus:border-cyan-500 focus:outline-none"
                        />
                      </td>
                      <td className="py-3 px-3">
                        <input
                          type="number"
                          min="0"
                          max="10080"
                          aria-label={`Warning minutes for ${row.label}`}
                          value={row.warning_minutes}
                          onChange={(e) =>
                            handleItemChange(
                              row.category,
                              "warning_minutes",
                              Number(e.target.value)
                            )
                          }
                          className="w-28 rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm tabular-nums focus:border-cyan-500 focus:outline-none"
                        />
                      </td>
                      <td className="py-3 px-3">
                        <label className="inline-flex items-center gap-2 text-xs text-slate-700">
                          <input
                            type="checkbox"
                            checked={Boolean(row.auto_escalate)}
                            onChange={(e) =>
                              handleItemChange(row.category, "auto_escalate", e.target.checked)
                            }
                            className="h-4 w-4 rounded border-slate-300 text-teal-600 focus:ring-cyan-500"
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
            <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800 flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>{formError}</span>
            </div>
          )}

          {savedNotice && (
            <div className="rounded-lg border border-teal-200 bg-teal-50 px-4 py-3 text-sm text-teal-900 flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-teal-600" />
              <span>{savedNotice}</span>
            </div>
          )}

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center gap-2 rounded-lg bg-teal-600 hover:bg-teal-700 disabled:opacity-60 px-5 py-2.5 text-sm font-medium text-white shadow-sm transition"
            >
              {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
              <span>{saving ? "Saving..." : "Save Settings"}</span>
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
