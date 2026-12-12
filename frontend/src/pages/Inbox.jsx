import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  Download,
  Eye,
  FileSpreadsheet,
  Inbox as InboxIcon,
  Loader2,
  MailPlus,
  Search,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import {
  ConfirmDialog,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
} from "../components/Feedback";
import { EmailCard } from "../components/EmailCard";
import { CategoryBadge, PriorityBadge, SentimentBadge } from "../components/PriorityBadge";
import { useAuth } from "../context/AuthContext";
import {
  fetchEmails,
  ingestEmail,
  loadSampleEmails,
  previewEmailFile,
  resetDemoData,
  uploadEmailFile,
} from "../services/api";

const TABS = [
  { id: "paste", label: "Paste Email", icon: MailPlus },
  { id: "upload", label: "Upload CSV / JSON", icon: FileSpreadsheet },
  { id: "sample", label: "Sample Inbox", icon: Sparkles },
];

const INITIAL_FORM = {
  sender_name: "",
  sender_email: "",
  subject: "",
  body: "",
  received_at: "",
};

export default function Inbox({ onNotify }) {
  const { user, organization } = useAuth();
  const isAdmin = user?.role === "administrator";
  const [searchParams, setSearchParams] = useSearchParams();
  const [activeTab, setActiveTab] = useState("paste");

  const [form, setForm] = useState(INITIAL_FORM);
  const [formError, setFormError] = useState("");
  const [submittingPaste, setSubmittingPaste] = useState(false);
  const [lastIngestResult, setLastIngestResult] = useState(null);

  const [selectedFile, setSelectedFile] = useState(null);
  const [dragOver, setDragOver] = useState(false);
  const [previewing, setPreviewing] = useState(false);
  const [previewData, setPreviewData] = useState(null);
  const [fieldMapping, setFieldMapping] = useState({});
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState("");
  const [batchResult, setBatchResult] = useState(null);

  const [selectedDataset, setSelectedDataset] = useState("active_industry");
  const [loadingSamples, setLoadingSamples] = useState(false);
  const [resettingDemo, setResettingDemo] = useState(false);
  const [confirmResetOpen, setConfirmResetOpen] = useState(false);
  const [sampleError, setSampleError] = useState("");

  const [emails, setEmails] = useState([]);
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState("");
  const [selectedEmail, setSelectedEmail] = useState(null);

  const [searchText, setSearchText] = useState(searchParams.get("q") || "");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [urgencyFilter, setUrgencyFilter] = useState("");
  const [sentimentFilter, setSentimentFilter] = useState("");
  const [outcomeFilter, setOutcomeFilter] = useState("");

  useEffect(() => {
    const qFromUrl = searchParams.get("q") || "";
    setSearchText(qFromUrl);
  }, [searchParams]);

  const loadEmails = useCallback(async () => {
    setListLoading(true);
    setListError("");
    try {
      const rows = await fetchEmails({
        category: categoryFilter,
        urgency: urgencyFilter,
        sentiment: sentimentFilter,
        q: searchText,
      });
      setEmails(rows);
    } catch (err) {
      setListError(err.message || "Failed to load emails.");
    } finally {
      setListLoading(false);
    }
  }, [categoryFilter, urgencyFilter, sentimentFilter, searchText]);

  useEffect(() => {
    loadEmails();
  }, [loadEmails]);

  const visibleEmails = useMemo(() => {
    if (!outcomeFilter) return emails;
    return emails.filter((e) => {
      const isFollowup = Boolean(e.reasoning_tags?.threading);
      return outcomeFilter === "followup" ? isFollowup : !isFollowup;
    });
  }, [emails, outcomeFilter]);

  async function handlePasteSubmit(e) {
    e.preventDefault();
    setFormError("");
    setLastIngestResult(null);

    if (!form.sender_email.trim() || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(form.sender_email.trim())) {
      setFormError("Please enter a valid sender email address.");
      return;
    }
    if (!form.subject.trim()) {
      setFormError("Please enter an email subject.");
      return;
    }
    if (!form.body.trim()) {
      setFormError("Please enter the email body.");
      return;
    }

    setSubmittingPaste(true);
    try {
      const payload = {
        sender_name: form.sender_name.trim() || null,
        sender_email: form.sender_email.trim(),
        subject: form.subject.trim(),
        body: form.body,
        received_at: form.received_at ? new Date(form.received_at).toISOString() : null,
      };
      const res = await ingestEmail(payload);
      setLastIngestResult(res);
      setForm(INITIAL_FORM);
      await loadEmails();
      onNotify?.({
        type: res.is_duplicate ? "error" : "success",
        title: res.is_duplicate ? "Duplicate email blocked" : "Email processed",
        message: res.message,
      });
    } catch (err) {
      setFormError(err.message || "Failed to analyze email.");
      onNotify?.({ type: "error", title: "Ingestion failed", message: err.message });
    } finally {
      setSubmittingPaste(false);
    }
  }

  async function runPreview(file, mappingOverride = null) {
    if (!file) return;
    setUploadError("");
    setBatchResult(null);
    setPreviewing(true);
    try {
      const data = await previewEmailFile(file, mappingOverride);
      setPreviewData(data);
      setFieldMapping(data.resolved_mapping || {});
    } catch (err) {
      setPreviewData(null);
      setUploadError(err.message || "Could not preview file.");
    } finally {
      setPreviewing(false);
    }
  }

  function handleFileSelected(file) {
    setSelectedFile(file || null);
    setPreviewData(null);
    setFieldMapping({});
    if (file) {
      runPreview(file);
    }
  }

  function handleDropFile(e) {
    e.preventDefault();
    setDragOver(false);
    const dropped = e.dataTransfer?.files?.[0];
    if (dropped) {
      handleFileSelected(dropped);
    }
  }

  async function handleFileUpload(e) {
    e.preventDefault();
    setUploadError("");
    setBatchResult(null);

    if (!selectedFile) {
      setUploadError("Please select or drop a .csv or .json file first.");
      return;
    }

    setUploading(true);
    try {
      const res = await uploadEmailFile(selectedFile, fieldMapping);
      setBatchResult(res);
      setPreviewData(null);
      await loadEmails();
      onNotify?.({
        type: res.failed_count > 0 && res.created_count === 0 ? "error" : "success",
        title: "Bulk upload processed",
        message: `${res.created_count} created, ${res.followup_count} merged, ${res.duplicate_count} duplicates, ${res.failed_count} failed.`,
      });
    } catch (err) {
      setUploadError(err.message || "Upload failed.");
      onNotify?.({ type: "error", title: "Upload failed", message: err.message });
    } finally {
      setUploading(false);
    }
  }

  function handleDownloadFailuresCsv() {
    if (!batchResult?.failures?.length) return;
    const esc = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const lines = [
      "row_index,sender_email,subject,error",
      ...batchResult.failures.map((f) =>
        [esc(f.row_index), esc(f.sender_email || ""), esc(f.subject || ""), esc(f.error)].join(",")
      ),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "mailpilot-import-errors.csv";
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  async function handleLoadSamples() {
    setSampleError("");
    setBatchResult(null);
    setLoadingSamples(true);
    try {
      const res = await loadSampleEmails(selectedDataset);
      setBatchResult(res);
      await loadEmails();
      onNotify?.({
        type: "success",
        title: "Sample Inbox loaded",
        message: `${res.created_count} tickets created, ${res.followup_count} follow-ups merged, ${res.duplicate_count} duplicates blocked.`,
      });
    } catch (err) {
      setSampleError(err.message || "Failed to load sample inbox.");
      onNotify?.({ type: "error", title: "Sample load failed", message: err.message });
    } finally {
      setLoadingSamples(false);
    }
  }

  async function handleResetDemo() {
    setConfirmResetOpen(false);
    setSampleError("");
    setResettingDemo(true);
    try {
      const res = await resetDemoData();
      setBatchResult(null);
      setLastIngestResult(null);
      setSelectedEmail(null);
      await loadEmails();
      onNotify?.({
        type: "success",
        title: "Demo data reset",
        message: `Cleared ${res.deleted_emails} emails and ${res.deleted_tickets} tickets (settings preserved).`,
      });
    } catch (err) {
      setSampleError(err.message || "Failed to reset demo data.");
      onNotify?.({ type: "error", title: "Reset failed", message: err.message });
    } finally {
      setResettingDemo(false);
    }
  }

  function handleSearchChange(value) {
    setSearchText(value);
    if (value.trim()) {
      setSearchParams({ q: value.trim() });
    } else {
      setSearchParams({});
    }
  }

  function clearFilters() {
    setSearchText("");
    setCategoryFilter("");
    setUrgencyFilter("");
    setSentimentFilter("");
    setOutcomeFilter("");
    setSearchParams({});
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Smart Inbox"
        subtitle="Ingest emails via paste, CSV/JSON upload, or repeatable synthetic sample data."
      />

      <div className="me-card rounded-xl p-5">
        <div className="flex flex-wrap gap-2 border-b border-line pb-4">
          {TABS.map(({ id, label, icon: Icon }) => {
            const active = activeTab === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => setActiveTab(id)}
                className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition-all ${
                  active
                    ? "me-nav-active text-ink"
                    : "bg-nav text-ink-muted hover:text-ink hover:bg-surface-muted/70 border border-line"
                }`}
              >
                <Icon className="h-4 w-4" />
                <span>{label}</span>
              </button>
            );
          })}
        </div>

        <div className="mt-5">
          {activeTab === "paste" && (
            <form onSubmit={handlePasteSubmit} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                <div>
                  <label htmlFor="sender-name" className="block text-xs font-medium text-ink mb-1">
                    Sender Name
                  </label>
                  <input
                    id="sender-name"
                    type="text"
                    value={form.sender_name}
                    onChange={(e) => setForm({ ...form, sender_name: e.target.value })}
                    placeholder="e.g. Rohan Sharma"
                    className="w-full rounded-lg border border-line bg-nav px-3 py-2 text-sm text-ink placeholder:text-ink-muted focus:border-electric focus:outline-none"
                  />
                </div>

                <div>
                  <label htmlFor="sender-email" className="block text-xs font-medium text-ink mb-1">
                    Sender Email <span className="text-terracotta">*</span>
                  </label>
                  <input
                    id="sender-email"
                    type="email"
                    required
                    value={form.sender_email}
                    onChange={(e) => setForm({ ...form, sender_email: e.target.value })}
                    placeholder="customer@example.com"
                    className="w-full rounded-lg border border-line bg-nav px-3 py-2 text-sm text-ink placeholder:text-ink-muted focus:border-electric focus:outline-none"
                  />
                </div>

                <div>
                  <label htmlFor="received-at" className="block text-xs font-medium text-ink mb-1">
                    Received Date &amp; Time (optional)
                  </label>
                  <input
                    id="received-at"
                    type="datetime-local"
                    value={form.received_at}
                    onChange={(e) => setForm({ ...form, received_at: e.target.value })}
                    className="w-full rounded-lg border border-line bg-nav px-3 py-2 text-sm text-ink placeholder:text-ink-muted focus:border-electric focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label htmlFor="email-subject" className="block text-xs font-medium text-ink mb-1">
                  Subject <span className="text-terracotta">*</span>
                </label>
                <input
                  id="email-subject"
                  type="text"
                  required
                  value={form.subject}
                  onChange={(e) => setForm({ ...form, subject: e.target.value })}
                  placeholder="e.g. Refund not received for ORD-12345"
                  className="w-full rounded-lg border border-line bg-white px-3 py-2 text-sm text-ink focus:border-forest focus:outline-none"
                />
              </div>

              <div>
                <label htmlFor="email-body" className="block text-xs font-medium text-ink mb-1">
                  Email Body <span className="text-terracotta">*</span>
                </label>
                <textarea
                  id="email-body"
                  rows={4}
                  required
                  value={form.body}
                  onChange={(e) => setForm({ ...form, body: e.target.value })}
                  placeholder="Paste the full customer email text..."
                  className="w-full rounded-lg border border-line bg-white px-3 py-2 text-sm text-ink focus:border-forest focus:outline-none"
                />
              </div>

              {formError && (
                <div className="rounded-lg border border-terracotta/40 bg-terracotta-soft px-3.5 py-2.5 text-sm text-terracotta-ink flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 shrink-0 text-terracotta" />
                  <span>{formError}</span>
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-3">
                <span className="text-xs text-ink-muted">
                  Runs duplicate check, classification, urgency/sentiment, extraction, and follow-up threading.
                </span>
                <button
                  type="submit"
                  disabled={submittingPaste}
                  className="inline-flex items-center gap-2 rounded-lg bg-royal hover:bg-electric me-primary-glow disabled:opacity-60 px-4 py-2 text-sm font-medium text-ink transition-all"
                >
                  {submittingPaste && <Loader2 className="h-4 w-4 animate-spin" />}
                  <span>{submittingPaste ? "Analyzing..." : "Analyze Email"}</span>
                </button>
              </div>

              {lastIngestResult && (
                <div
                  className={`rounded-lg border p-3.5 text-sm flex flex-wrap items-center justify-between gap-3 ${
                    lastIngestResult.is_duplicate
                      ? "bg-[#FACC15]/15 border-[#FACC15]/45 text-[#FACC15]"
                      : "bg-[#22C55E]/15 border-[#22C55E]/40 text-[#22C55E]"
                  }`}
                >
                  <div className="flex items-center gap-2">
                    <CheckCircle2 className="h-4 w-4 shrink-0" />
                    <span>{lastIngestResult.message}</span>
                  </div>
                  {lastIngestResult.ticket && (
                    <Link
                      to={`/tickets/${lastIngestResult.ticket.id}`}
                      className="font-semibold underline underline-offset-2"
                    >
                      Open {lastIngestResult.ticket.ticket_number}
                    </Link>
                  )}
                </div>
              )}
            </form>
          )}

          {activeTab === "upload" && (
            <form onSubmit={handleFileUpload} className="space-y-4">
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOver(true);
                }}
                onDragLeave={() => setDragOver(false)}
                onDrop={handleDropFile}
                className={`rounded-xl border-2 border-dashed p-5 transition-colors ${
                  dragOver ? "border-neon bg-royal/15" : "border-electric/30 bg-nav/80"
                }`}
              >
                <label htmlFor="bulk-file" className="block text-sm font-medium text-ink">
                  Drag &amp; drop CSV/JSON file here, or browse from disk
                </label>
                <p className="mt-1 text-xs text-ink-muted">
                  Supports <code>.csv</code> and <code>.json</code> with automatic column detection &amp; mapping (<code>sender_email</code>, <code>subject</code>, <code>body</code>, optional <code>sender_name</code>, <code>received_at</code>).
                </p>
                <input
                  id="bulk-file"
                  type="file"
                  accept=".csv,.json,text/csv,application/json"
                  onChange={(e) => handleFileSelected(e.target.files?.[0] || null)}
                  className="mt-3 block w-full text-sm text-ink file:mr-4 file:rounded-lg file:border-0 file:bg-royal file:px-3.5 file:py-2 file:text-xs file:font-medium file:text-ink hover:file:bg-electric"
                />
              </div>

              {previewing && (
                <div className="rounded-lg bg-royal/15 border border-electric/35 p-3 flex items-center gap-2.5 text-sm text-ice">
                  <Loader2 className="h-4 w-4 animate-spin text-neon" />
                  <span>Validating file structure, mapping fields, and scanning duplicates...</span>
                </div>
              )}

              {previewData && !previewing && (
                <div className="rounded-xl border border-line bg-nav/80 p-4 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-sm font-semibold text-ink">
                      <Eye className="h-4 w-4 text-neon" />
                      <span>Pre-Import Preview: {previewData.filename}</span>
                    </div>
                    <div className="flex flex-wrap gap-2 text-xs">
                      <span className="rounded-full bg-[#22C55E]/15 border border-[#22C55E]/35 px-2.5 py-0.5 font-medium text-[#22C55E]">
                        {previewData.valid_count} Ready
                      </span>
                      <span className="rounded-full bg-[#FACC15]/15 border border-[#FACC15]/35 px-2.5 py-0.5 font-medium text-[#FACC15]">
                        {previewData.duplicate_count} Duplicates
                      </span>
                      <span className="rounded-full bg-[#EF4444]/15 border border-[#EF4444]/35 px-2.5 py-0.5 font-medium text-[#EF4444]">
                        {previewData.invalid_count} Invalid
                      </span>
                    </div>
                  </div>

                  {previewData.detected_columns?.length > 0 && (
                    <div className="rounded-lg bg-surface border border-line p-3 space-y-2">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-ink">Field Mapping</span>
                        <button
                          type="button"
                          onClick={() => runPreview(selectedFile, fieldMapping)}
                          className="text-xs font-medium text-ice hover:text-neon hover:underline"
                        >
                          Re-validate Mapping
                        </button>
                      </div>
                      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
                        {["sender_email", "subject", "body", "sender_name", "received_at", "message_id"].map(
                          (target) => (
                            <div key={target}>
                              <label className="block text-[11px] text-ink-muted mb-0.5">
                                {target}
                              </label>
                              <select
                                value={fieldMapping[target] || ""}
                                onChange={(e) =>
                                  setFieldMapping((prev) => ({
                                    ...prev,
                                    [target]: e.target.value,
                                  }))
                                }
                                className="w-full rounded border border-line bg-nav px-2 py-1 text-xs text-ink"
                              >
                                <option value="">Auto / None</option>
                                {previewData.detected_columns.map((col) => (
                                  <option key={col} value={col}>
                                    {col}
                                  </option>
                                ))}
                              </select>
                            </div>
                          )
                        )}
                      </div>
                    </div>
                  )}

                  {previewData.rows?.length > 0 && (
                    <div className="max-h-56 overflow-auto rounded-lg border border-line bg-surface">
                      <table className="w-full text-left text-xs">
                        <thead>
                          <tr className="border-b border-line bg-nav/80 text-[11px] uppercase text-ink-muted">
                            <th className="py-1.5 px-2.5">Row</th>
                            <th className="py-1.5 px-2.5">Status</th>
                            <th className="py-1.5 px-2.5">Sender</th>
                            <th className="py-1.5 px-2.5">Subject</th>
                            <th className="py-1.5 px-2.5">Note</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-line/60">
                          {previewData.rows.slice(0, 25).map((r) => (
                            <tr key={r.row_index}>
                              <td className="py-1.5 px-2.5 tabular-nums text-ink-muted">
                                #{r.row_index}
                              </td>
                              <td className="py-1.5 px-2.5">
                                <span
                                  className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                                    r.status === "ready"
                                      ? "bg-[#22C55E]/15 text-[#22C55E]"
                                      : r.status === "duplicate"
                                        ? "bg-[#FACC15]/15 text-[#FACC15]"
                                        : "bg-[#EF4444]/15 text-[#EF4444]"
                                  }`}
                                >
                                  {r.status}
                                </span>
                              </td>
                              <td className="py-1.5 px-2.5 truncate max-w-[160px] text-ink">
                                {r.sender_email || "—"}
                              </td>
                              <td className="py-1.5 px-2.5 truncate max-w-[200px] text-ink">
                                {r.subject || "—"}
                              </td>
                              <td className="py-1.5 px-2.5 text-ink-muted truncate max-w-[220px]">
                                {r.error || "Valid"}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              )}

              {uploading && (
                <div className="rounded-lg bg-royal/15 border border-electric/35 p-3 flex items-center gap-2.5 text-sm text-ice">
                  <Loader2 className="h-4 w-4 animate-spin text-neon" />
                  <span>Uploading and running AI triage pipeline on valid records...</span>
                </div>
              )}

              {uploadError && (
                <div className="rounded-lg border border-[#EF4444]/40 bg-[#EF4444]/15 px-3.5 py-2.5 text-sm text-[#EF4444]">
                  {uploadError}
                </div>
              )}

              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="submit"
                  disabled={uploading || previewing || !selectedFile}
                  className="inline-flex items-center gap-2 rounded-lg bg-royal hover:bg-electric me-primary-glow disabled:opacity-50 px-4 py-2 text-sm font-medium text-ink transition-all"
                >
                  <Upload className="h-4 w-4" />
                  <span>
                    {uploading
                      ? "Processing..."
                      : previewData
                        ? `Import ${previewData.valid_count} Ready Records`
                        : "Upload & Process"}
                  </span>
                </button>
              </div>
            </form>
          )}

          {activeTab === "sample" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-sm text-ink-muted max-w-2xl">
                  Load a repeatable synthetic dataset tailored to your workspace industry or test any
                  PS01 / vertical inbox scenario. Re-importing blocks duplicates cleanly.
                </p>
                {organization && (
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-royal/20 border border-electric/35 px-3 py-1 text-xs font-medium text-ice capitalize">
                    <Building2 className="h-3.5 w-3.5 text-neon" />
                    Workspace Industry: {organization.industry}
                  </span>
                )}
              </div>

              <div className="max-w-sm">
                <label
                  htmlFor="sample-dataset-select"
                  className="block text-xs font-medium text-ink mb-1"
                >
                  Sample Dataset Preset
                </label>
                <select
                  id="sample-dataset-select"
                  value={selectedDataset}
                  onChange={(e) => setSelectedDataset(e.target.value)}
                  className="w-full rounded-lg border border-line bg-nav px-3 py-2 text-sm text-ink focus:border-electric focus:outline-none"
                >
                  <option value="active_industry">
                    Active Workspace Industry ({organization?.industry || "ecommerce"})
                  </option>
                  <option value="default">PS01 Standard E-Commerce (24 Synthetic Emails)</option>
                  <option value="healthcare">Healthcare Clinic Ops (8 Synthetic Emails)</option>
                  <option value="education">Education &amp; Campus Desk (7 Synthetic Emails)</option>
                  <option value="it">IT &amp; Software SaaS (7 Synthetic Emails)</option>
                  <option value="corporate">Corporate &amp; Vendor Ops (6 Synthetic Emails)</option>
                </select>
              </div>

              {sampleError && (
                <div className="rounded-lg border border-terracotta/40 bg-terracotta-soft px-3.5 py-2.5 text-sm text-terracotta-ink">
                  {sampleError}
                </div>
              )}

              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={handleLoadSamples}
                  disabled={loadingSamples || resettingDemo}
                  className="inline-flex items-center gap-2 rounded-lg bg-royal hover:bg-electric me-primary-glow disabled:opacity-60 px-4 py-2.5 text-sm font-medium text-ink transition-all"
                >
                  {loadingSamples ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Sparkles className="h-4 w-4" />
                  )}
                  <span>
                    {loadingSamples ? "Loading Sample Inbox..." : "Load Selected Sample Inbox"}
                  </span>
                </button>

                {isAdmin && (
                  <button
                    type="button"
                    onClick={() => setConfirmResetOpen(true)}
                    disabled={loadingSamples || resettingDemo || emails.length === 0}
                    className="inline-flex items-center gap-2 rounded-lg border border-terracotta/40 bg-terracotta-soft hover:bg-terracotta-soft/80 disabled:opacity-50 px-4 py-2.5 text-sm font-medium text-terracotta-ink transition-colors"
                  >
                    {resettingDemo ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Trash2 className="h-4 w-4" />
                    )}
                    <span>{resettingDemo ? "Resetting..." : "Reset Demo Data"}</span>
                  </button>
                )}
              </div>
            </div>
          )}

          {batchResult && (
            <div className="mt-5 rounded-xl border border-line bg-nav/80 p-4 space-y-3">
              <div className="text-sm font-semibold text-ink">
                Batch Processing Outcome ({batchResult.total_rows} rows)
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs">
                <div className="rounded-lg bg-surface border border-line p-2.5">
                  <div className="text-ink-muted">New Tickets</div>
                  <div className="mt-0.5 text-base font-semibold text-ice tabular-nums">
                    {batchResult.created_count}
                  </div>
                </div>
                <div className="rounded-lg bg-surface border border-line p-2.5">
                  <div className="text-ink-muted">Follow-ups Merged</div>
                  <div className="mt-0.5 text-base font-semibold text-[#22C55E] tabular-nums">
                    {batchResult.followup_count}
                  </div>
                </div>
                <div className="rounded-lg bg-surface border border-line p-2.5">
                  <div className="text-ink-muted">Duplicates Blocked</div>
                  <div className="mt-0.5 text-base font-semibold text-[#FACC15] tabular-nums">
                    {batchResult.duplicate_count}
                  </div>
                </div>
                <div className="rounded-lg bg-surface border border-line p-2.5">
                  <div className="text-ink-muted">Validation Failed</div>
                  <div className="mt-0.5 text-base font-semibold text-[#EF4444] tabular-nums">
                    {batchResult.failed_count}
                  </div>
                </div>
              </div>

              {batchResult.failures?.length > 0 && (
                <div className="rounded-lg border border-[#EF4444]/40 bg-[#EF4444]/15 p-3 text-xs text-[#EF4444] space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold">
                      Failed rows ({batchResult.failures.length}):
                    </span>
                    <button
                      type="button"
                      onClick={handleDownloadFailuresCsv}
                      className="inline-flex items-center gap-1.5 rounded-md border border-[#EF4444]/40 bg-surface px-2.5 py-1 text-[11px] font-medium text-ink hover:bg-surface-muted transition-colors"
                    >
                      <Download className="h-3.5 w-3.5" />
                      <span>Download Error Report (CSV)</span>
                    </button>
                  </div>
                  <div className="space-y-1">
                    {batchResult.failures.map((f) => (
                      <div key={f.row_index}>
                        Row {f.row_index} ({f.sender_email || "no sender"}): {f.error}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      <div className="me-card rounded-xl p-4 space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="relative lg:col-span-2">
            <Search className="h-4 w-4 text-ink-muted absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="search"
              value={searchText}
              onChange={(e) => handleSearchChange(e.target.value)}
              placeholder="Search sender, subject, or message text..."
              aria-label="Search imported emails"
              className="w-full rounded-lg border border-line bg-nav pl-9 pr-3 py-2 text-sm text-ink placeholder:text-ink-muted focus:border-electric focus:outline-none"
            />
          </div>

          <select
            aria-label="Filter by category"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="rounded-lg border border-line px-3 py-2 text-sm bg-nav text-ink focus:border-electric focus:outline-none"
          >
            <option value="">All Categories</option>
            <option value="bug_report">Bug Report</option>
            <option value="refund_request">Refund Request</option>
            <option value="general_inquiry">General Inquiry</option>
            <option value="spam">Spam</option>
          </select>

          <select
            aria-label="Filter by urgency"
            value={urgencyFilter}
            onChange={(e) => setUrgencyFilter(e.target.value)}
            className="rounded-lg border border-line px-3 py-2 text-sm bg-nav text-ink focus:border-electric focus:outline-none"
          >
            <option value="">All Urgencies</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>

          <div className="flex gap-2">
            <select
              aria-label="Filter by sentiment"
              value={sentimentFilter}
              onChange={(e) => setSentimentFilter(e.target.value)}
              className="flex-1 rounded-lg border border-line px-3 py-2 text-sm bg-nav text-ink focus:border-electric focus:outline-none"
            >
              <option value="">All Sentiments</option>
              <option value="negative">Negative</option>
              <option value="neutral">Neutral</option>
              <option value="positive">Positive</option>
            </select>
            <select
              aria-label="Filter by processing status"
              value={outcomeFilter}
              onChange={(e) => setOutcomeFilter(e.target.value)}
              className="flex-1 rounded-lg border border-line px-3 py-2 text-sm bg-nav text-ink focus:border-electric focus:outline-none"
            >
              <option value="">All Outcomes</option>
              <option value="new_ticket">New Issue</option>
              <option value="followup">Follow-up Merged</option>
            </select>
          </div>
        </div>
      </div>

      {listLoading && <LoadingState message="Loading imported emails..." rows={4} />}

      {!listLoading && listError && (
        <ErrorState title="Could not load Smart Inbox" message={listError} onRetry={loadEmails} />
      )}

      {!listLoading && !listError && visibleEmails.length === 0 && (
        <EmptyState
          icon={InboxIcon}
          title={
            searchText || categoryFilter || urgencyFilter || sentimentFilter || outcomeFilter
              ? "No emails match your current filters"
              : "Smart Inbox is empty"
          }
          description={
            searchText || categoryFilter || urgencyFilter || sentimentFilter || outcomeFilter
              ? "Try clearing your search or filters to view all imported messages."
              : "Paste an email above, upload a CSV/JSON file, or click Sample Inbox to load 24 realistic support emails."
          }
          action={
            searchText || categoryFilter || urgencyFilter || sentimentFilter || outcomeFilter ? (
              <button
                type="button"
                onClick={clearFilters}
                className="rounded-lg border border-line bg-surface px-4 py-2 text-sm font-medium text-ink hover:bg-surface-muted"
              >
                Clear Filters
              </button>
            ) : (
              <button
                type="button"
                onClick={() => {
                  setActiveTab("sample");
                  handleLoadSamples();
                }}
                className="rounded-lg bg-royal hover:bg-electric me-primary-glow px-4 py-2 text-sm font-medium text-ink transition-all"
              >
                Load Sample Inbox
              </button>
            )
          }
        />
      )}

      {!listLoading && !listError && visibleEmails.length > 0 && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 items-start">
          <div className={`space-y-3 ${selectedEmail ? "lg:col-span-2" : "lg:col-span-3"}`}>
            {visibleEmails.map((email) => (
              <EmailCard
                key={email.id}
                email={email}
                selected={selectedEmail?.id === email.id}
                onSelect={(item) =>
                  setSelectedEmail((prev) => (prev?.id === item.id ? null : item))
                }
              />
            ))}
          </div>

          {selectedEmail && (
            <aside className="me-card rounded-xl p-5 space-y-4 lg:sticky lg:top-20">
              <div className="flex items-start justify-between gap-2">
                <h3 className="text-sm font-semibold text-ink break-words">
                  {selectedEmail.subject}
                </h3>
                <button
                  type="button"
                  onClick={() => setSelectedEmail(null)}
                  className="text-xs text-ink-muted hover:text-ink"
                >
                  Close
                </button>
              </div>

              <div className="flex flex-wrap gap-1.5">
                <CategoryBadge category={selectedEmail.category} />
                <PriorityBadge urgency={selectedEmail.urgency} />
                <SentimentBadge sentiment={selectedEmail.sentiment} />
              </div>

              <div className="text-xs space-y-1.5 text-ink-muted border-t border-line pt-3">
                <div>
                  <strong className="text-ink">From:</strong>{" "}
                  {selectedEmail.sender_name
                    ? `${selectedEmail.sender_name} (${selectedEmail.sender_email})`
                    : selectedEmail.sender_email}
                </div>
                <div>
                  <strong className="text-ink">Order ID:</strong>{" "}
                  {selectedEmail.extracted_data?.order_id || "—"}
                </div>
                <div>
                  <strong className="text-ink">Account ID:</strong>{" "}
                  {selectedEmail.extracted_data?.account_id || "—"}
                </div>
                <div>
                  <strong className="text-ink">Phone:</strong>{" "}
                  {selectedEmail.extracted_data?.phone || "—"}
                </div>
                <div>
                  <strong className="text-ink">Summary:</strong>{" "}
                  {selectedEmail.extracted_data?.summary || "—"}
                </div>
                {selectedEmail.extracted_data?.industry_fields &&
                  Object.entries(selectedEmail.extracted_data.industry_fields).map(
                    ([k, v]) => (
                      <div key={k}>
                        <strong className="text-ink capitalize">
                          {k.replace(/_/g, " ")}:
                        </strong>{" "}
                        {v}
                      </div>
                    )
                  )}
              </div>

              {selectedEmail.reasoning_tags && (
                <div className="border-t border-line pt-3 space-y-1.5">
                  <div className="text-xs font-semibold text-ink">Reasoning Tags</div>
                  <div className="flex flex-wrap gap-1">
                    {[
                      ...(selectedEmail.reasoning_tags.category || []),
                      ...(selectedEmail.reasoning_tags.urgency || []),
                      ...(selectedEmail.reasoning_tags.sentiment || []),
                    ].map((tag, i) => (
                      <span
                        key={`${tag}-${i}`}
                        className="rounded bg-surface-muted px-2 py-0.5 text-[11px] text-ink"
                      >
                        {tag}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              <div className="border-t border-line pt-3">
                <div className="text-xs font-semibold text-ink mb-1">Original Email Body</div>
                <pre className="whitespace-pre-wrap font-sans text-xs text-ink bg-nav rounded-lg p-3 border border-line max-h-56 overflow-y-auto">
                  {selectedEmail.body}
                </pre>
              </div>

              {selectedEmail.ticket_id && (
                <Link
                  to={`/tickets/${selectedEmail.ticket_id}`}
                  className="block w-full text-center rounded-lg bg-royal hover:bg-electric me-primary-glow px-3.5 py-2 text-sm font-medium text-ink transition-all"
                >
                  View Ticket {selectedEmail.ticket_number || `#${selectedEmail.ticket_id}`}
                </Link>
              )}
            </aside>
          )}
        </div>
      )}

      <ConfirmDialog
        open={confirmResetOpen}
        title="Reset Demo Data?"
        description="This will permanently remove all imported emails, tickets, and activity history so you can start a clean demo. Your SLA and threading settings will be preserved."
        confirmLabel="Reset Demo Data"
        destructive
        onConfirm={handleResetDemo}
        onCancel={() => setConfirmResetOpen(false)}
      />
    </div>
  );
}
