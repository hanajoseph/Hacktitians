import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  Building2,
  CheckCheck,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Download,
  Eye,
  FileSpreadsheet,
  Inbox as InboxIcon,
  Loader2,
  MailPlus,
  Search,
  SlidersHorizontal,
  Sparkles,
  Star,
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
import { GmailConnectionCard } from "../components/GmailConnectionCard";
import {
  CategoryBadge,
  EmailCategoryBadge,
  EmailFlagBadge,
  NeedsReviewBadge,
  PriorityBadge,
  SentimentBadge,
} from "../components/PriorityBadge";
import { useAuth } from "../context/AuthContext";
import {
  bulkSetEmailsRead,
  createTicketFromEmail,
  fetchEmailFeed,
  ingestEmail,
  loadSampleEmails,
  openEmailRecord,
  previewEmailFile,
  resetDemoData,
  setEmailReadState,
  updateEmailOverrides,
  uploadEmailFile,
} from "../services/api";

const EMAIL_CATEGORIES_LIST = [
  { value: "personal", label: "Personal" },
  { value: "professional_work", label: "Professional / Work" },
  { value: "transactional", label: "Transactional" },
  { value: "promotional", label: "Promotional" },
  { value: "shopping", label: "Shopping" },
  { value: "financial_security", label: "Financial / Security" },
  { value: "healthcare", label: "Healthcare" },
  { value: "notifications", label: "Notifications" },
  { value: "spam", label: "Spam" },
  { value: "other", label: "Other" },
];

const ALL_FLAGS = ["starred", "important", "urgent", "critical", "promotional", "spam"];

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
  const [feedMeta, setFeedMeta] = useState({
    total: 0,
    unread_count: 0,
    not_opened_count: 0,
    page: 1,
    page_size: 12,
    total_pages: 1,
  });
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState("");
  const [selectedEmail, setSelectedEmail] = useState(null);
  const [bodyViewMode, setBodyViewMode] = useState("text");
  const [savingOverride, setSavingOverride] = useState(false);

  const [searchText, setSearchText] = useState(searchParams.get("q") || "");
  const [debouncedSearch, setDebouncedSearch] = useState(searchParams.get("q") || "");
  const [categoryFilter, setCategoryFilter] = useState(searchParams.get("category") || "");
  const [emailCategoryFilter, setEmailCategoryFilter] = useState(searchParams.get("email_category") || "");
  const [needsReviewOnly, setNeedsReviewOnly] = useState(searchParams.get("needs_review") === "true");
  const [urgencyFilter, setUrgencyFilter] = useState(searchParams.get("urgency") || "");
  const [sentimentFilter, setSentimentFilter] = useState(searchParams.get("sentiment") || "");
  const [outcomeFilter, setOutcomeFilter] = useState("");
  const [readStatusFilter, setReadStatusFilter] = useState(searchParams.get("read_status") || "all");
  const [flagFilter, setFlagFilter] = useState(searchParams.get("flag") || "");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [sortBy, setSortBy] = useState("newest");
  const [showAdvancedFilters, setShowAdvancedFilters] = useState(false);
  const [page, setPage] = useState(1);

  useEffect(() => {
    const qFromUrl = searchParams.get("q");
    if (qFromUrl !== null) {
      setSearchText(qFromUrl);
      setDebouncedSearch(qFromUrl);
    }
    const catFromUrl = searchParams.get("category");
    if (catFromUrl !== null) setCategoryFilter(catFromUrl);
    const ecFromUrl = searchParams.get("email_category");
    if (ecFromUrl !== null) setEmailCategoryFilter(ecFromUrl);
    const nrFromUrl = searchParams.get("needs_review");
    if (nrFromUrl !== null) setNeedsReviewOnly(nrFromUrl === "true");
    const urgFromUrl = searchParams.get("urgency");
    if (urgFromUrl !== null) setUrgencyFilter(urgFromUrl);
    const rsFromUrl = searchParams.get("read_status");
    if (rsFromUrl !== null) setReadStatusFilter(rsFromUrl || "all");
    const flFromUrl = searchParams.get("flag");
    if (flFromUrl !== null) setFlagFilter(flFromUrl);
  }, [searchParams]);

  useEffect(() => {
    const emailIdParam = searchParams.get("email_id");
    if (!emailIdParam) return;
    let cancelled = false;
    openEmailRecord(emailIdParam)
      .then((opened) => {
        if (!cancelled && opened) {
          setSelectedEmail(opened);
        }
      })
      .catch(() => {});
    const nextParams = new URLSearchParams(searchParams);
    nextParams.delete("email_id");
    setSearchParams(nextParams, { replace: true });
    return () => {
      cancelled = true;
    };
  }, [searchParams, setSearchParams]);

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchText);
      setPage(1);
    }, 250);
    return () => clearTimeout(timer);
  }, [searchText]);

  useEffect(() => {
    const gmailState = searchParams.get("gmail");
    if (!gmailState) return;
    if (gmailState === "connected") {
      const linkedEmail = searchParams.get("email");
      onNotify?.({
        type: "success",
        title: "Gmail connected",
        message: linkedEmail
          ? `Authorized Gmail mailbox ${linkedEmail}. Click Sync Now to import messages.`
          : "Gmail authorized cleanly. Click Sync Now to import messages.",
      });
    } else if (gmailState === "error") {
      const reason = searchParams.get("reason") || "Authorization failed.";
      onNotify?.({
        type: "error",
        title: "Gmail connection error",
        message: reason,
      });
    }
    const nextParams = new URLSearchParams(searchParams);
    nextParams.delete("gmail");
    nextParams.delete("email");
    nextParams.delete("reason");
    setSearchParams(nextParams, { replace: true });
  }, [onNotify, searchParams, setSearchParams]);

  const loadEmails = useCallback(async () => {
    setListLoading(true);
    setListError("");
    try {
      const feed = await fetchEmailFeed({
        category: categoryFilter,
        email_category: emailCategoryFilter,
        needs_review: needsReviewOnly ? "true" : "",
        urgency: urgencyFilter,
        sentiment: sentimentFilter,
        read_status: readStatusFilter === "all" ? "" : readStatusFilter,
        flag: flagFilter,
        date_from: dateFrom,
        date_to: dateTo,
        q: debouncedSearch,
        sort_by: sortBy,
        page,
        page_size: 12,
      });
      setEmails(feed.items || []);
      setFeedMeta({
        total: feed.total || 0,
        unread_count: feed.unread_count || 0,
        not_opened_count: feed.not_opened_count || 0,
        page: feed.page || 1,
        page_size: feed.page_size || 12,
        total_pages: feed.total_pages || 1,
      });
    } catch (err) {
      setListError(err.message || "Failed to load emails.");
    } finally {
      setListLoading(false);
    }
  }, [
    categoryFilter,
    emailCategoryFilter,
    needsReviewOnly,
    urgencyFilter,
    sentimentFilter,
    readStatusFilter,
    flagFilter,
    dateFrom,
    dateTo,
    debouncedSearch,
    sortBy,
    page,
  ]);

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
    setDebouncedSearch("");
    setCategoryFilter("");
    setEmailCategoryFilter("");
    setNeedsReviewOnly(false);
    setUrgencyFilter("");
    setSentimentFilter("");
    setOutcomeFilter("");
    setReadStatusFilter("all");
    setFlagFilter("");
    setDateFrom("");
    setDateTo("");
    setSortBy("newest");
    setPage(1);
    setSearchParams({});
  }

  async function handleInspectEmail(item) {
    if (selectedEmail?.id === item.id) {
      setSelectedEmail(null);
      return;
    }
    setSelectedEmail(item);
    try {
      const updated = await openEmailRecord(item.id);
      setSelectedEmail(updated);
      setEmails((prev) => prev.map((row) => (row.id === updated.id ? updated : row)));
      if (!item.is_read && updated.is_read) {
        setFeedMeta((prev) => ({
          ...prev,
          unread_count: Math.max(0, prev.unread_count - 1),
          not_opened_count: !item.is_opened ? Math.max(0, prev.not_opened_count - 1) : prev.not_opened_count,
        }));
      }
    } catch {
      // Preserve detail preview cleanly even if background open mark fails.
    }
  }

  async function handleToggleRead(item) {
    const nextRead = !item.is_read;
    try {
      const updated = await setEmailReadState(item.id, nextRead);
      setEmails((prev) => prev.map((row) => (row.id === updated.id ? updated : row)));
      if (selectedEmail?.id === updated.id) {
        setSelectedEmail(updated);
      }
      setFeedMeta((prev) => ({
        ...prev,
        unread_count: Math.max(0, prev.unread_count + (nextRead ? -1 : 1)),
      }));
    } catch (err) {
      onNotify?.({
        type: "error",
        title: "Read state update failed",
        message: err.message || "Could not update read status.",
      });
    }
  }

  async function handleMarkVisibleRead() {
    const unreadIds = visibleEmails.filter((e) => !e.is_read).map((e) => e.id);
    if (unreadIds.length === 0) return;
    try {
      await bulkSetEmailsRead(unreadIds, true);
      await loadEmails();
      onNotify?.({
        type: "success",
        title: "Marked as read",
        message: `Marked ${unreadIds.length} visible email(s) as read.`,
      });
    } catch (err) {
      onNotify?.({
        type: "error",
        title: "Bulk update failed",
        message: err.message || "Could not mark emails read.",
      });
    }
  }

  async function handlePromoteToTicket() {
    if (!selectedEmail) return;
    setSavingOverride(true);
    try {
      const res = await createTicketFromEmail(selectedEmail.id);
      if (res?.email) {
        setSelectedEmail(res.email);
        setEmails((prev) => prev.map((row) => (row.id === res.email.id ? res.email : row)));
      }
      onNotify?.({
        type: "success",
        title: "Support ticket ready",
        message: res?.message || "Created support ticket from email.",
      });
    } catch (err) {
      onNotify?.({
        type: "error",
        title: "Could not create ticket",
        message: err.message || "Failed to convert email into ticket.",
      });
    } finally {
      setSavingOverride(false);
    }
  }

  async function handleEmailOverride(payload, successTitle = "Classification updated") {
    if (!selectedEmail) return;
    setSavingOverride(true);
    try {
      const updated = await updateEmailOverrides(selectedEmail.id, payload);
      setSelectedEmail(updated);
      setEmails((prev) => prev.map((item) => (item.id === updated.id ? updated : item)));
      onNotify?.({
        type: "success",
        title: successTitle,
        message: "Manual override saved and logged to audit history.",
      });
    } catch (err) {
      onNotify?.({
        type: "error",
        title: "Override failed",
        message: err.message || "Could not save manual email update.",
      });
    } finally {
      setSavingOverride(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Smart Inbox"
        subtitle="Connect your personal Gmail mailbox or ingest emails via paste, CSV/JSON upload, or repeatable sample datasets."
      />

      <GmailConnectionCard onNotify={onNotify} onSynced={loadEmails} />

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
                    : "bg-canvas text-ink-muted hover:text-ink hover:bg-surface-muted/70 border border-line"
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
                    className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink placeholder:text-ink-muted focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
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
                    className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink placeholder:text-ink-muted focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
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
                    className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink placeholder:text-ink-muted focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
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
                  className="inline-flex items-center gap-2 rounded-lg me-primary-glow disabled:opacity-60 px-4 py-2 text-sm font-medium text-white transition-all"
                >
                  {submittingPaste && <Loader2 className="h-4 w-4 animate-spin" />}
                  <span>{submittingPaste ? "Analyzing..." : "Analyze Email"}</span>
                </button>
              </div>

              {lastIngestResult && (
                <div
                  className={`rounded-lg border p-3.5 text-sm flex flex-wrap items-center justify-between gap-3 ${
                    lastIngestResult.is_duplicate
                      ? "bg-gold-soft border-gold/45 text-gold-ink"
                      : "bg-priority-green-soft border-priority-green/40 text-priority-green-ink"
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
                  dragOver ? "border-[#20B8C0] bg-sage" : "border-line bg-canvas"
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
                  className="mt-3 block w-full text-sm text-ink file:mr-4 file:rounded-lg file:border-0 file:bg-ink file:px-3.5 file:py-2 file:text-xs file:font-medium file:text-surface hover:file:bg-ink/90"
                />
              </div>

              {previewing && (
                <div className="rounded-lg bg-sage border border-[#20B8C0]/35 p-3 flex items-center gap-2.5 text-sm text-ice">
                  <Loader2 className="h-4 w-4 animate-spin text-[#20B8C0]" />
                  <span>Validating file structure, mapping fields, and scanning duplicates...</span>
                </div>
              )}

              {previewData && !previewing && (
                <div className="rounded-xl border border-line bg-canvas p-4 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-sm font-semibold text-ink">
                      <Eye className="h-4 w-4 text-[#20B8C0]" />
                      <span>Pre-Import Preview: {previewData.filename}</span>
                    </div>
                    <div className="flex flex-wrap gap-2 text-xs">
                      <span className="rounded-full bg-priority-green-soft border border-priority-green/35 px-2.5 py-0.5 font-medium text-priority-green-ink">
                        {previewData.valid_count} Ready
                      </span>
                      <span className="rounded-full bg-gold-soft border border-gold/35 px-2.5 py-0.5 font-medium text-gold-ink">
                        {previewData.duplicate_count} Duplicates
                      </span>
                      <span className="rounded-full bg-terracotta-soft border border-terracotta/35 px-2.5 py-0.5 font-medium text-terracotta-ink">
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
                          className="text-xs font-medium text-ice hover:text-[#20B8C0] hover:underline"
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
                                className="w-full rounded border border-line bg-canvas px-2 py-1 text-xs text-ink"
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
                          <tr className="border-b border-line bg-canvas text-[11px] uppercase text-ink-muted">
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
                                      ? "bg-priority-green-soft text-priority-green-ink"
                                      : r.status === "duplicate"
                                        ? "bg-gold-soft text-gold-ink"
                                        : "bg-terracotta-soft text-terracotta-ink"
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
                <div className="rounded-lg bg-sage border border-[#20B8C0]/35 p-3 flex items-center gap-2.5 text-sm text-ice">
                  <Loader2 className="h-4 w-4 animate-spin text-[#20B8C0]" />
                  <span>Uploading and running AI triage pipeline on valid records...</span>
                </div>
              )}

              {uploadError && (
                <div className="rounded-lg border border-terracotta/35 bg-terracotta-soft px-3.5 py-2.5 text-sm text-terracotta-ink">
                  {uploadError}
                </div>
              )}

              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="submit"
                  disabled={uploading || previewing || !selectedFile}
                  className="inline-flex items-center gap-2 rounded-lg me-primary-glow disabled:opacity-50 px-4 py-2 text-sm font-medium text-white transition-all"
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
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-sage border border-[#20B8C0]/35 px-3 py-1 text-xs font-medium text-ice capitalize">
                    <Building2 className="h-3.5 w-3.5 text-[#20B8C0]" />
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
                  className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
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
                  className="inline-flex items-center gap-2 rounded-lg me-primary-glow disabled:opacity-60 px-4 py-2.5 text-sm font-medium text-white transition-all"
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
            <div className="mt-5 rounded-xl border border-line bg-canvas p-4 space-y-3">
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
                  <div className="mt-0.5 text-base font-semibold text-priority-green-ink tabular-nums">
                    {batchResult.followup_count}
                  </div>
                </div>
                <div className="rounded-lg bg-surface border border-line p-2.5">
                  <div className="text-ink-muted">Duplicates Blocked</div>
                  <div className="mt-0.5 text-base font-semibold text-gold-ink tabular-nums">
                    {batchResult.duplicate_count}
                  </div>
                </div>
                <div className="rounded-lg bg-surface border border-line p-2.5">
                  <div className="text-ink-muted">Validation Failed</div>
                  <div className="mt-0.5 text-base font-semibold text-terracotta-ink tabular-nums">
                    {batchResult.failed_count}
                  </div>
                </div>
              </div>

              {batchResult.failures?.length > 0 && (
                <div className="rounded-lg border border-terracotta/35 bg-terracotta-soft p-3 text-xs text-terracotta-ink space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold">
                      Failed rows ({batchResult.failures.length}):
                    </span>
                    <button
                      type="button"
                      onClick={handleDownloadFailuresCsv}
                      className="inline-flex items-center gap-1.5 rounded-md border border-terracotta/35 bg-surface px-2.5 py-1 text-[11px] font-medium text-ink hover:bg-surface-muted transition-colors"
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
        <div className="flex flex-wrap items-center justify-between gap-2 pb-1 border-b border-line/70 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#20B8C0]/15 border border-[#20B8C0]/40 px-2.5 py-0.5 font-semibold text-[#0E7C82] tabular-nums">
              {feedMeta.unread_count} Unread
            </span>
            <span className="rounded-full bg-surface-muted border border-line px-2.5 py-0.5 text-ink-muted tabular-nums">
              {feedMeta.not_opened_count} Not yet opened
            </span>
            <span className="text-ink-muted tabular-nums">
              {feedMeta.total} matching email{feedMeta.total === 1 ? "" : "s"}
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {visibleEmails.some((e) => !e.is_read) && (
              <button
                type="button"
                onClick={handleMarkVisibleRead}
                className="inline-flex items-center gap-1 rounded-lg border border-line bg-canvas px-2.5 py-1 text-xs font-medium text-ink hover:border-[#20B8C0] transition-colors"
              >
                <CheckCheck className="h-3.5 w-3.5 text-[#20B8C0]" />
                <span>Mark page read</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => setShowAdvancedFilters((prev) => !prev)}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors ${
                showAdvancedFilters || flagFilter || dateFrom || dateTo
                  ? "border-[#20B8C0] bg-[#20B8C0]/10 text-[#0E7C82]"
                  : "border-line bg-canvas text-ink hover:border-[#20B8C0]"
              }`}
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              <span>Flags &amp; Dates</span>
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="relative lg:col-span-2">
            <Search className="h-4 w-4 text-ink-muted absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="search"
              value={searchText}
              onChange={(e) => handleSearchChange(e.target.value)}
              placeholder="Search sender, subject, body, IDs, or ticket #..."
              aria-label="Search imported emails"
              className="w-full rounded-lg border border-line bg-canvas pl-9 pr-3 py-2 text-sm text-ink placeholder:text-ink-muted focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
            />
          </div>

          <select
            aria-label="Sort emails"
            value={sortBy}
            onChange={(e) => {
              setSortBy(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-line px-3 py-2 text-sm bg-canvas text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
          >
            <option value="newest">Sort: Newest to Oldest</option>
            <option value="oldest">Sort: Oldest to Newest</option>
            <option value="critical_to_low">Sort: Critical to Low</option>
            <option value="high_to_low">Sort: High to Low</option>
            <option value="low_to_high">Sort: Low to High</option>
            <option value="important_first">Sort: Important First</option>
            <option value="urgent_first">Sort: Urgent First</option>
          </select>

          <select
            aria-label="Filter by read status"
            value={readStatusFilter}
            onChange={(e) => {
              setReadStatusFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-line px-3 py-2 text-sm bg-canvas text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
          >
            <option value="all">Read Status: All Emails</option>
            <option value="unread">Unread Emails</option>
            <option value="read">Read Emails</option>
            <option value="not_opened">Not Yet Opened</option>
          </select>

          <select
            aria-label="Filter by urgency"
            value={urgencyFilter}
            onChange={(e) => {
              setUrgencyFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-line px-3 py-2 text-sm bg-canvas text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
          >
            <option value="">All Priorities</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 pt-1">
          <select
            aria-label="Filter by 10-category intelligence"
            value={emailCategoryFilter}
            onChange={(e) => {
              setEmailCategoryFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-line px-3 py-1.5 text-xs bg-canvas text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
          >
            <option value="">All Email Intelligence Categories (10)</option>
            {EMAIL_CATEGORIES_LIST.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by category"
            value={categoryFilter}
            onChange={(e) => {
              setCategoryFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-line px-3 py-1.5 text-xs bg-canvas text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
          >
            <option value="">All Support Categories</option>
            <option value="bug_report">Bug Report</option>
            <option value="refund_request">Refund Request</option>
            <option value="general_inquiry">General Inquiry</option>
            <option value="spam">Spam</option>
          </select>

          <select
            aria-label="Filter by sentiment"
            value={sentimentFilter}
            onChange={(e) => {
              setSentimentFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-line px-3 py-1.5 text-xs bg-canvas text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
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
            className="rounded-lg border border-line px-3 py-1.5 text-xs bg-canvas text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
          >
            <option value="">All Outcomes</option>
            <option value="new_ticket">New Issue</option>
            <option value="followup">Follow-up Merged</option>
          </select>

          <button
            type="button"
            onClick={() => {
              setNeedsReviewOnly((prev) => !prev);
              setPage(1);
            }}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
              needsReviewOnly
                ? "border-gold bg-gold-soft text-gold-ink"
                : "border-line bg-canvas text-ink-muted hover:text-ink"
            }`}
          >
            <AlertTriangle className="h-3.5 w-3.5" />
            <span>{needsReviewOnly ? "Showing Needs Review Only" : "Needs Review Queue"}</span>
          </button>

          {(searchText ||
            categoryFilter ||
            emailCategoryFilter ||
            needsReviewOnly ||
            urgencyFilter ||
            sentimentFilter ||
            outcomeFilter ||
            readStatusFilter !== "all" ||
            flagFilter ||
            dateFrom ||
            dateTo ||
            sortBy !== "newest") && (
            <button
              type="button"
              onClick={clearFilters}
              className="rounded-lg border border-line bg-surface px-2.5 py-1.5 text-xs font-medium text-ink hover:border-terracotta"
            >
              Clear All
            </button>
          )}
        </div>

        {showAdvancedFilters && (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2 border-t border-line/70">
            <div>
              <label htmlFor="filter-flag" className="block text-[11px] font-medium text-ink-muted mb-1">
                Flag Filter
              </label>
              <select
                id="filter-flag"
                value={flagFilter}
                onChange={(e) => {
                  setFlagFilter(e.target.value);
                  setPage(1);
                }}
                className="w-full rounded-lg border border-line px-3 py-1.5 text-xs bg-canvas text-ink focus:border-[#20B8C0] focus:outline-none"
              >
                <option value="">All Flags</option>
                {ALL_FLAGS.map((f) => (
                  <option key={f} value={f} className="capitalize">
                    {f.charAt(0).toUpperCase() + f.slice(1)}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="filter-date-from" className="block text-[11px] font-medium text-ink-muted mb-1">
                Received From
              </label>
              <input
                id="filter-date-from"
                type="date"
                value={dateFrom}
                onChange={(e) => {
                  setDateFrom(e.target.value);
                  setPage(1);
                }}
                className="w-full rounded-lg border border-line px-3 py-1.5 text-xs bg-canvas text-ink focus:border-[#20B8C0] focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="filter-date-to" className="block text-[11px] font-medium text-ink-muted mb-1">
                Received To
              </label>
              <input
                id="filter-date-to"
                type="date"
                value={dateTo}
                onChange={(e) => {
                  setDateTo(e.target.value);
                  setPage(1);
                }}
                className="w-full rounded-lg border border-line px-3 py-1.5 text-xs bg-canvas text-ink focus:border-[#20B8C0] focus:outline-none"
              />
            </div>
          </div>
        )}
      </div>

      {listLoading && <LoadingState message="Loading imported emails..." rows={4} />}

      {!listLoading && listError && (
        <ErrorState title="Could not load Smart Inbox" message={listError} onRetry={loadEmails} />
      )}

      {!listLoading && !listError && visibleEmails.length === 0 && (
        <EmptyState
          icon={InboxIcon}
          title={
            searchText ||
            categoryFilter ||
            emailCategoryFilter ||
            needsReviewOnly ||
            urgencyFilter ||
            sentimentFilter ||
            outcomeFilter
              ? "No emails match your current filters"
              : "Smart Inbox is empty"
          }
          description={
            searchText ||
            categoryFilter ||
            emailCategoryFilter ||
            needsReviewOnly ||
            urgencyFilter ||
            sentimentFilter ||
            outcomeFilter
              ? "Try clearing your search or filters to view all imported messages."
              : "Paste an email above, upload a CSV/JSON file, or click Sample Inbox to load 24 realistic support emails."
          }
          action={
            searchText ||
            categoryFilter ||
            emailCategoryFilter ||
            needsReviewOnly ||
            urgencyFilter ||
            sentimentFilter ||
            outcomeFilter ? (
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
                className="rounded-lg me-primary-glow px-4 py-2 text-sm font-medium text-white transition-all"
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
                onSelect={handleInspectEmail}
                onToggleRead={handleToggleRead}
              />
            ))}

            {feedMeta.total_pages > 1 && (
              <div className="me-card rounded-xl px-4 py-3 flex items-center justify-between gap-3 text-xs">
                <span className="text-ink-muted tabular-nums">
                  Page {feedMeta.page} of {feedMeta.total_pages} ({feedMeta.total} total)
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={feedMeta.page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="inline-flex items-center gap-1 rounded-lg border border-line bg-canvas px-3 py-1.5 font-medium text-ink disabled:opacity-50 hover:border-[#20B8C0]"
                  >
                    <ChevronLeft className="h-3.5 w-3.5" />
                    <span>Prev</span>
                  </button>
                  <button
                    type="button"
                    disabled={feedMeta.page >= feedMeta.total_pages}
                    onClick={() => setPage((p) => Math.min(feedMeta.total_pages, p + 1))}
                    className="inline-flex items-center gap-1 rounded-lg border border-line bg-canvas px-3 py-1.5 font-medium text-ink disabled:opacity-50 hover:border-[#20B8C0]"
                  >
                    <span>Next</span>
                    <ChevronRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            )}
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

              <div className="flex flex-wrap gap-1.5 items-center">
                {selectedEmail.email_category && (
                  <EmailCategoryBadge emailCategory={selectedEmail.email_category} />
                )}
                <CategoryBadge category={selectedEmail.category} />
                <PriorityBadge urgency={selectedEmail.urgency} />
                <SentimentBadge sentiment={selectedEmail.sentiment} />
                {selectedEmail.needs_review && <NeedsReviewBadge />}
                {(selectedEmail.flags || []).map((flag) => (
                  <EmailFlagBadge key={flag} flag={flag} />
                ))}
              </div>

              {/* Human Classification, Priority & Flag Override Controls */}
              <div className="rounded-lg border border-line bg-canvas p-3 space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-semibold uppercase tracking-wide text-ink-muted">
                    Classification &amp; Flags
                  </span>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      disabled={savingOverride}
                      onClick={() =>
                        handleEmailOverride({ toggle_flag: "starred" }, "Star flag updated")
                      }
                      className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] font-medium border transition-colors ${
                        (selectedEmail.flags || []).includes("starred")
                          ? "bg-gold-soft border-gold text-gold-ink"
                          : "bg-surface border-line text-ink-muted hover:text-ink"
                      }`}
                    >
                      <Star className="h-3 w-3" />
                      <span>
                        {(selectedEmail.flags || []).includes("starred") ? "Starred" : "Star"}
                      </span>
                    </button>
                    {selectedEmail.needs_review && (
                      <button
                        type="button"
                        disabled={savingOverride}
                        onClick={() =>
                          handleEmailOverride(
                            { needs_review: false, reason: "Verified in Inbox inspector" },
                            "Marked as reviewed"
                          )
                        }
                        className="rounded px-2 py-0.5 text-[11px] font-medium me-primary-glow text-white"
                      >
                        Approve Review
                      </button>
                    )}
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <div>
                    <label htmlFor="override-email-cat" className="block text-[11px] text-ink-muted mb-1">
                      Inbox Category
                    </label>
                    <select
                      id="override-email-cat"
                      disabled={savingOverride}
                      value={selectedEmail.email_category || "other"}
                      onChange={(e) =>
                        handleEmailOverride({
                          email_category: e.target.value,
                          reason: "Manual recategorisation from Inbox",
                        })
                      }
                      className="w-full rounded border border-line bg-surface px-2 py-1 text-xs text-ink focus:border-[#20B8C0] focus:outline-none"
                    >
                      {EMAIL_CATEGORIES_LIST.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label htmlFor="override-email-prio" className="block text-[11px] text-ink-muted mb-1">
                      Priority Level
                    </label>
                    <select
                      id="override-email-prio"
                      disabled={savingOverride}
                      value={selectedEmail.urgency}
                      onChange={(e) =>
                        handleEmailOverride(
                          {
                            urgency: e.target.value,
                            reason: "Manual priority override from Inbox",
                          },
                          "Priority updated"
                        )
                      }
                      className="w-full rounded border border-line bg-surface px-2 py-1 text-xs text-ink focus:border-[#20B8C0] focus:outline-none"
                    >
                      <option value="critical">Critical</option>
                      <option value="high">High</option>
                      <option value="medium">Medium</option>
                      <option value="low">Low</option>
                    </select>
                  </div>
                </div>

                <div className="flex flex-wrap gap-1 pt-0.5">
                  {ALL_FLAGS.map((flagName) => {
                    const active = (selectedEmail.flags || []).includes(flagName);
                    return (
                      <button
                        key={flagName}
                        type="button"
                        disabled={savingOverride}
                        onClick={() =>
                          handleEmailOverride(
                            { toggle_flag: flagName },
                            `Toggled '${flagName}' flag`
                          )
                        }
                        className={`rounded-full px-2 py-0.5 text-[10px] font-medium border capitalize transition-colors ${
                          active
                            ? "bg-[#101B2D] text-[#F7F8FA] border-[#101B2D]"
                            : "bg-surface text-ink-muted border-line hover:border-[#20B8C0]"
                        }`}
                      >
                        {active ? `✓ ${flagName}` : `+ ${flagName}`}
                      </button>
                    );
                  })}
                </div>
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
                      ...(selectedEmail.reasoning_tags.email_intelligence?.tags || []),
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
                <div className="flex items-center justify-between gap-2 mb-1.5">
                  <div className="text-xs font-semibold text-ink">
                    Original Email Body
                    {selectedEmail.gmail_message_id && (
                      <span className="ml-2 rounded bg-surface-muted px-1.5 py-0.5 text-[10px] font-mono text-ink-muted">
                        Gmail: {selectedEmail.gmail_message_id}
                      </span>
                    )}
                  </div>
                  {selectedEmail.html_body_safe && (
                    <div className="inline-flex rounded border border-line bg-canvas p-0.5 text-[11px]">
                      <button
                        type="button"
                        onClick={() => setBodyViewMode("text")}
                        className={`px-2 py-0.5 rounded ${
                          bodyViewMode === "text"
                            ? "bg-surface text-ink font-medium"
                            : "text-ink-muted"
                        }`}
                      >
                        Text
                      </button>
                      <button
                        type="button"
                        onClick={() => setBodyViewMode("html")}
                        className={`px-2 py-0.5 rounded ${
                          bodyViewMode === "html"
                            ? "bg-surface text-ink font-medium"
                            : "text-ink-muted"
                        }`}
                      >
                        Safe HTML
                      </button>
                    </div>
                  )}
                </div>
                {bodyViewMode === "html" && selectedEmail.html_body_safe ? (
                  <iframe
                    title="Sanitized HTML email content"
                    sandbox=""
                    srcDoc={`<!doctype html><html><body style="font-family:sans-serif;font-size:12px;margin:8px;color:#101B2D;">${selectedEmail.html_body_safe}</body></html>`}
                    className="w-full h-56 rounded-lg border border-line bg-white"
                  />
                ) : (
                  <pre className="whitespace-pre-wrap font-sans text-xs text-ink bg-canvas rounded-lg p-3 border border-line max-h-56 overflow-y-auto">
                    {selectedEmail.body}
                  </pre>
                )}
              </div>

              {selectedEmail.ticket_id ? (
                <Link
                  to={`/tickets/${selectedEmail.ticket_id}`}
                  className="block w-full text-center rounded-lg me-primary-glow px-3.5 py-2 text-sm font-medium text-white transition-all"
                >
                  View Ticket {selectedEmail.ticket_number || `#${selectedEmail.ticket_id}`}
                </Link>
              ) : (
                <button
                  type="button"
                  disabled={savingOverride}
                  onClick={handlePromoteToTicket}
                  className="block w-full text-center rounded-lg me-primary-glow px-3.5 py-2 text-sm font-medium text-white transition-all disabled:opacity-60"
                >
                  Create Support Ticket from Email
                </button>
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
