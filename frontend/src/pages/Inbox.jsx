import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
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
import {
  fetchEmails,
  ingestEmail,
  loadSampleEmails,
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
  const [searchParams, setSearchParams] = useSearchParams();
  const [activeTab, setActiveTab] = useState("paste");

  // Paste form state (preserved if request fails)
  const [form, setForm] = useState(INITIAL_FORM);
  const [formError, setFormError] = useState("");
  const [submittingPaste, setSubmittingPaste] = useState(false);
  const [lastIngestResult, setLastIngestResult] = useState(null);

  // Bulk upload state
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState("");
  const [batchResult, setBatchResult] = useState(null);

  // Sample loader & demo reset state
  const [loadingSamples, setLoadingSamples] = useState(false);
  const [resettingDemo, setResettingDemo] = useState(false);
  const [confirmResetOpen, setConfirmResetOpen] = useState(false);
  const [sampleError, setSampleError] = useState("");

  // Inbox listing & filters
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

  async function handleFileUpload(e) {
    e.preventDefault();
    setUploadError("");
    setBatchResult(null);

    if (!selectedFile) {
      setUploadError("Please select a .csv or .json file first.");
      return;
    }

    setUploading(true);
    try {
      const res = await uploadEmailFile(selectedFile);
      setBatchResult(res);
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

  async function handleLoadSamples() {
    setSampleError("");
    setBatchResult(null);
    setLoadingSamples(true);
    try {
      const res = await loadSampleEmails();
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

      {/* Ingestion Panel */}
      <div className="rounded-xl bg-white border border-slate-200 shadow-sm p-5">
        <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-4">
          {TABS.map(({ id, label, icon: Icon }) => {
            const active = activeTab === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => setActiveTab(id)}
                className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition ${
                  active
                    ? "bg-slate-900 text-cyan-300 shadow-sm"
                    : "bg-slate-100 text-slate-700 hover:bg-slate-200"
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
                  <label htmlFor="sender-name" className="block text-xs font-medium text-slate-700 mb-1">
                    Sender Name
                  </label>
                  <input
                    id="sender-name"
                    type="text"
                    value={form.sender_name}
                    onChange={(e) => setForm({ ...form, sender_name: e.target.value })}
                    placeholder="e.g. Rohan Sharma"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-cyan-500 focus:outline-none"
                  />
                </div>

                <div>
                  <label htmlFor="sender-email" className="block text-xs font-medium text-slate-700 mb-1">
                    Sender Email <span className="text-rose-600">*</span>
                  </label>
                  <input
                    id="sender-email"
                    type="email"
                    required
                    value={form.sender_email}
                    onChange={(e) => setForm({ ...form, sender_email: e.target.value })}
                    placeholder="customer@example.com"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-cyan-500 focus:outline-none"
                  />
                </div>

                <div>
                  <label htmlFor="received-at" className="block text-xs font-medium text-slate-700 mb-1">
                    Received Date &amp; Time (optional)
                  </label>
                  <input
                    id="received-at"
                    type="datetime-local"
                    value={form.received_at}
                    onChange={(e) => setForm({ ...form, received_at: e.target.value })}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-cyan-500 focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label htmlFor="email-subject" className="block text-xs font-medium text-slate-700 mb-1">
                  Subject <span className="text-rose-600">*</span>
                </label>
                <input
                  id="email-subject"
                  type="text"
                  required
                  value={form.subject}
                  onChange={(e) => setForm({ ...form, subject: e.target.value })}
                  placeholder="e.g. Refund not received for ORD-12345"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-cyan-500 focus:outline-none"
                />
              </div>

              <div>
                <label htmlFor="email-body" className="block text-xs font-medium text-slate-700 mb-1">
                  Email Body <span className="text-rose-600">*</span>
                </label>
                <textarea
                  id="email-body"
                  rows={4}
                  required
                  value={form.body}
                  onChange={(e) => setForm({ ...form, body: e.target.value })}
                  placeholder="Paste the full customer email text..."
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-cyan-500 focus:outline-none"
                />
              </div>

              {formError && (
                <div className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-800 flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 shrink-0" />
                  <span>{formError}</span>
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-3">
                <span className="text-xs text-slate-500">
                  Runs duplicate check, classification, urgency/sentiment, extraction, and follow-up threading.
                </span>
                <button
                  type="submit"
                  disabled={submittingPaste}
                  className="inline-flex items-center gap-2 rounded-lg bg-teal-600 hover:bg-teal-700 disabled:opacity-60 px-4 py-2 text-sm font-medium text-white shadow-sm transition"
                >
                  {submittingPaste && <Loader2 className="h-4 w-4 animate-spin" />}
                  <span>{submittingPaste ? "Analyzing..." : "Analyze Email"}</span>
                </button>
              </div>

              {lastIngestResult && (
                <div
                  className={`rounded-lg border p-3.5 text-sm flex flex-wrap items-center justify-between gap-3 ${
                    lastIngestResult.is_duplicate
                      ? "bg-amber-50 border-amber-200 text-amber-900"
                      : "bg-teal-50 border-teal-200 text-teal-900"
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
              <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 p-5">
                <label htmlFor="bulk-file" className="block text-sm font-medium text-slate-800">
                  Choose CSV or JSON file
                </label>
                <p className="mt-1 text-xs text-slate-500">
                  Expected fields: <code>sender_email</code>, <code>subject</code>, <code>body</code> (optional:{" "}
                  <code>sender_name</code>, <code>received_at</code>, <code>message_id</code>).
                </p>
                <input
                  id="bulk-file"
                  type="file"
                  accept=".csv,.json,text/csv,application/json"
                  onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                  className="mt-3 block w-full text-sm text-slate-700 file:mr-4 file:rounded-lg file:border-0 file:bg-slate-900 file:px-3.5 file:py-2 file:text-xs file:font-medium file:text-cyan-300 hover:file:bg-slate-800"
                />
              </div>

              {uploading && (
                <div className="rounded-lg bg-cyan-50 border border-cyan-200 p-3 flex items-center gap-2.5 text-sm text-cyan-900">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Uploading and analyzing records...</span>
                </div>
              )}

              {uploadError && (
                <div className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-800">
                  {uploadError}
                </div>
              )}

              <button
                type="submit"
                disabled={uploading}
                className="inline-flex items-center gap-2 rounded-lg bg-teal-600 hover:bg-teal-700 disabled:opacity-60 px-4 py-2 text-sm font-medium text-white shadow-sm transition"
              >
                <Upload className="h-4 w-4" />
                <span>{uploading ? "Processing..." : "Upload & Process"}</span>
              </button>
            </form>
          )}

          {activeTab === "sample" && (
            <div className="space-y-4">
              <p className="text-sm text-slate-600">
                Load our synthetic 24-email hackathon dataset covering critical production bugs, refund
                requests, follow-up threads, duplicate complaints, cross-customer separation, and SLA
                edge cases. Re-clicking safely suppresses duplicates without multiplying records.
              </p>

              {sampleError && (
                <div className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-800">
                  {sampleError}
                </div>
              )}

              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={handleLoadSamples}
                  disabled={loadingSamples || resettingDemo}
                  className="inline-flex items-center gap-2 rounded-lg bg-teal-600 hover:bg-teal-700 disabled:opacity-60 px-4 py-2.5 text-sm font-medium text-white shadow-sm transition"
                >
                  {loadingSamples ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Sparkles className="h-4 w-4" />
                  )}
                  <span>
                    {loadingSamples
                      ? "Loading Sample Inbox..."
                      : "Load Sample Inbox (24 Synthetic Emails)"}
                  </span>
                </button>

                <button
                  type="button"
                  onClick={() => setConfirmResetOpen(true)}
                  disabled={loadingSamples || resettingDemo || emails.length === 0}
                  className="inline-flex items-center gap-2 rounded-lg border border-rose-300 bg-rose-50 hover:bg-rose-100 disabled:opacity-50 px-4 py-2.5 text-sm font-medium text-rose-800 transition"
                >
                  {resettingDemo ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Trash2 className="h-4 w-4" />
                  )}
                  <span>{resettingDemo ? "Resetting..." : "Reset Demo Data"}</span>
                </button>
              </div>
            </div>
          )}

          {batchResult && (
            <div className="mt-5 rounded-xl border border-slate-200 bg-slate-50 p-4 space-y-3">
              <div className="text-sm font-semibold text-slate-900">
                Batch Processing Outcome ({batchResult.total_rows} rows)
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs">
                <div className="rounded-lg bg-white border border-slate-200 p-2.5">
                  <div className="text-slate-500">New Tickets</div>
                  <div className="mt-0.5 text-base font-semibold text-teal-700 tabular-nums">
                    {batchResult.created_count}
                  </div>
                </div>
                <div className="rounded-lg bg-white border border-slate-200 p-2.5">
                  <div className="text-slate-500">Follow-ups Merged</div>
                  <div className="mt-0.5 text-base font-semibold text-cyan-700 tabular-nums">
                    {batchResult.followup_count}
                  </div>
                </div>
                <div className="rounded-lg bg-white border border-slate-200 p-2.5">
                  <div className="text-slate-500">Duplicates Blocked</div>
                  <div className="mt-0.5 text-base font-semibold text-amber-700 tabular-nums">
                    {batchResult.duplicate_count}
                  </div>
                </div>
                <div className="rounded-lg bg-white border border-slate-200 p-2.5">
                  <div className="text-slate-500">Validation Failed</div>
                  <div className="mt-0.5 text-base font-semibold text-rose-700 tabular-nums">
                    {batchResult.failed_count}
                  </div>
                </div>
              </div>

              {batchResult.failures?.length > 0 && (
                <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900 space-y-1">
                  <div className="font-semibold">Failed rows:</div>
                  {batchResult.failures.map((f) => (
                    <div key={f.row_index}>
                      Row {f.row_index} ({f.sender_email || "no sender"}): {f.error}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Search & Filters */}
      <div className="rounded-xl bg-white border border-slate-200 shadow-sm p-4 space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="relative lg:col-span-2">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="search"
              value={searchText}
              onChange={(e) => handleSearchChange(e.target.value)}
              placeholder="Search sender, subject, or message text..."
              aria-label="Search imported emails"
              className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-sm focus:border-cyan-500 focus:outline-none"
            />
          </div>

          <select
            aria-label="Filter by category"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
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
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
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
              className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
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
              className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
            >
              <option value="">All Outcomes</option>
              <option value="new_ticket">New Issue</option>
              <option value="followup">Follow-up Merged</option>
            </select>
          </div>
        </div>
      </div>

      {/* Inbox List + Optional Inspector */}
      {listLoading && <LoadingState message="Loading imported emails..." rows={4} />}

      {!listLoading && listError && (
        <ErrorState title="Could not load Smart Inbox" message={listError} onRetry={loadEmails} />
      )}

      {!listLoading && !listError && visibleEmails.length === 0 && (
        <EmptyState
          icon={InboxIcon}
          title={searchText || categoryFilter || urgencyFilter || sentimentFilter || outcomeFilter
            ? "No emails match your current filters"
            : "Smart Inbox is empty"}
          description={
            searchText || categoryFilter || urgencyFilter || sentimentFilter || outcomeFilter
              ? "Try clearing your search or filters to view all imported messages."
              : "Paste an email above, upload a CSV/JSON file, or click Sample Inbox to load 22 realistic support emails."
          }
          action={
            searchText || categoryFilter || urgencyFilter || sentimentFilter || outcomeFilter ? (
              <button
                type="button"
                onClick={clearFilters}
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50"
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
                className="rounded-lg bg-teal-600 hover:bg-teal-700 px-4 py-2 text-sm font-medium text-white"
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
            <aside className="rounded-xl bg-white border border-slate-200 shadow-sm p-5 space-y-4 lg:sticky lg:top-20">
              <div className="flex items-start justify-between gap-2">
                <h3 className="text-sm font-semibold text-slate-900 break-words">
                  {selectedEmail.subject}
                </h3>
                <button
                  type="button"
                  onClick={() => setSelectedEmail(null)}
                  className="text-xs text-slate-500 hover:text-slate-800"
                >
                  Close
                </button>
              </div>

              <div className="flex flex-wrap gap-1.5">
                <CategoryBadge category={selectedEmail.category} />
                <PriorityBadge urgency={selectedEmail.urgency} />
                <SentimentBadge sentiment={selectedEmail.sentiment} />
              </div>

              <div className="text-xs space-y-1.5 text-slate-600 border-t border-slate-100 pt-3">
                <div>
                  <strong>From:</strong>{" "}
                  {selectedEmail.sender_name
                    ? `${selectedEmail.sender_name} (${selectedEmail.sender_email})`
                    : selectedEmail.sender_email}
                </div>
                <div>
                  <strong>Order ID:</strong> {selectedEmail.extracted_data?.order_id || "—"}
                </div>
                <div>
                  <strong>Account ID:</strong> {selectedEmail.extracted_data?.account_id || "—"}
                </div>
                <div>
                  <strong>Phone:</strong> {selectedEmail.extracted_data?.phone || "—"}
                </div>
                <div>
                  <strong>Summary:</strong> {selectedEmail.extracted_data?.summary || "—"}
                </div>
              </div>

              {selectedEmail.reasoning_tags && (
                <div className="border-t border-slate-100 pt-3 space-y-1.5">
                  <div className="text-xs font-semibold text-slate-700">Reasoning Tags</div>
                  <div className="flex flex-wrap gap-1">
                    {[
                      ...(selectedEmail.reasoning_tags.category || []),
                      ...(selectedEmail.reasoning_tags.urgency || []),
                      ...(selectedEmail.reasoning_tags.sentiment || []),
                    ].map((tag, i) => (
                      <span
                        key={`${tag}-${i}`}
                        className="rounded bg-slate-100 px-2 py-0.5 text-[11px] text-slate-700"
                      >
                        {tag}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              <div className="border-t border-slate-100 pt-3">
                <div className="text-xs font-semibold text-slate-700 mb-1">Original Email Body</div>
                <pre className="whitespace-pre-wrap font-sans text-xs text-slate-700 bg-slate-50 rounded-lg p-3 border border-slate-200 max-h-56 overflow-y-auto">
                  {selectedEmail.body}
                </pre>
              </div>

              {selectedEmail.ticket_id && (
                <Link
                  to={`/tickets/${selectedEmail.ticket_id}`}
                  className="block w-full text-center rounded-lg bg-teal-600 hover:bg-teal-700 px-3.5 py-2 text-sm font-medium text-white transition"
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
