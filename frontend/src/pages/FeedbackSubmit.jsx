import { useCallback, useEffect, useState } from "react";
import { MessageSquareHeart, Send, Star } from "lucide-react";
import { EmptyState, ErrorState, LoadingState, PageHeader } from "../components/Feedback";
import { fetchMyFeedback, submitFeedback } from "../services/api";

const FEEDBACK_CATEGORIES = [
  "User Experience",
  "Design and Interface",
  "Email Management",
  "AI Classification",
  "Customer Support",
  "Performance",
  "Bug Report",
  "Feature Request",
  "Other",
];

const STATUS_STYLE = {
  pending: "bg-gold-soft text-gold-ink border-gold/40",
  reviewed: "bg-[#20B8C0]/15 text-[#0E7C82] border-[#20B8C0]/40",
  resolved: "bg-sage text-forest-ink border-forest/35",
};

export default function FeedbackSubmit({ onNotify }) {
  const [rating, setRating] = useState(5);
  const [category, setCategory] = useState("User Experience");
  const [title, setTitle] = useState("");
  const [message, setMessage] = useState("");
  const [suggestions, setSuggestions] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const rows = await fetchMyFeedback();
      setHistory(Array.isArray(rows) ? rows : []);
    } catch (err) {
      setError(err.message || "Failed to load feedback history.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  async function handleSubmit(e) {
    e.preventDefault();
    if (title.trim().length < 3 || message.trim().length < 5) {
      onNotify?.({
        type: "error",
        title: "Validation required",
        message: "Please provide a clear title and feedback message.",
      });
      return;
    }
    setSubmitting(true);
    try {
      const created = await submitFeedback({
        rating,
        category,
        title: title.trim(),
        message: message.trim(),
        suggestions: suggestions.trim() || null,
      });
      setHistory((prev) => [created, ...prev]);
      setTitle("");
      setMessage("");
      setSuggestions("");
      setRating(5);
      onNotify?.({
        type: "success",
        title: "Feedback submitted",
        message: "Thank you — your review has been saved for the platform team.",
      });
    } catch (err) {
      onNotify?.({ type: "error", title: "Submit failed", message: err.message });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Send Feedback & Reviews"
        subtitle="Share your rating, feature requests, or bug notes directly with MailPilot Platform Administrators."
      />

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <form onSubmit={handleSubmit} className="lg:col-span-6 me-card rounded-xl p-5 space-y-4">
          <h2 className="text-base font-semibold text-ink">Submit Platform Review</h2>

          <div>
            <div className="text-xs font-medium text-ink mb-1.5">Overall Star Rating</div>
            <div className="flex items-center gap-1.5">
              {[1, 2, 3, 4, 5].map((star) => (
                <button
                  key={star}
                  type="button"
                  onClick={() => setRating(star)}
                  aria-label={`Rate ${star} star${star > 1 ? "s" : ""}`}
                  className={`p-1.5 rounded-lg border transition-colors ${
                    star <= rating
                      ? "border-gold/60 bg-gold-soft text-gold-ink"
                      : "border-line bg-canvas text-ink-muted hover:border-[#20B8C0]"
                  }`}
                >
                  <Star className={`h-5 w-5 ${star <= rating ? "fill-current" : ""}`} />
                </button>
              ))}
              <span className="ml-2 text-xs font-semibold text-ink">{rating} / 5</span>
            </div>
          </div>

          <div>
            <label htmlFor="fb-category" className="block text-xs font-medium text-ink mb-1">
              Category
            </label>
            <select
              id="fb-category"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
            >
              {FEEDBACK_CATEGORIES.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="fb-title" className="block text-xs font-medium text-ink mb-1">
              Feedback Title
            </label>
            <input
              id="fb-title"
              type="text"
              required
              minLength={3}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Short summary of your feedback"
              className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="fb-message" className="block text-xs font-medium text-ink mb-1">
              Feedback Message
            </label>
            <textarea
              id="fb-message"
              rows={4}
              required
              minLength={5}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder="Tell us what worked well or what should be improved..."
              className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="fb-suggestions" className="block text-xs font-medium text-ink mb-1">
              Suggestions (Optional)
            </label>
            <textarea
              id="fb-suggestions"
              rows={2}
              value={suggestions}
              onChange={(e) => setSuggestions(e.target.value)}
              placeholder="Any specific features or workflow changes you would like to see..."
              className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink focus:bg-surface focus:border-[#20B8C0] focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-lg me-primary-glow disabled:opacity-60 px-4 py-2 text-sm font-medium text-white"
          >
            <Send className="h-4 w-4" />
            <span>{submitting ? "Submitting..." : "Submit Feedback"}</span>
          </button>
        </form>

        <section className="lg:col-span-6 space-y-4">
          <div className="me-card rounded-xl p-5 space-y-3">
            <h2 className="text-base font-semibold text-ink">
              My Submitted Reviews ({history.length})
            </h2>
            {loading && <LoadingState message="Loading your submitted feedback..." rows={3} />}
            {!loading && error && (
              <ErrorState title="Unable to load history" message={error} onRetry={loadHistory} />
            )}
            {!loading && !error && history.length === 0 && (
              <EmptyState
                icon={MessageSquareHeart}
                title="No reviews submitted yet"
                description="Your feedback submissions and administrative status updates will appear here."
              />
            )}
            {!loading && !error && history.length > 0 && (
              <ul className="space-y-3">
                {history.map((item) => (
                  <li key={item.id} className="rounded-xl border border-line bg-canvas p-3.5 space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-ink">{item.title}</span>
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[11px] font-medium capitalize ${
                          STATUS_STYLE[item.status] || STATUS_STYLE.pending
                        }`}
                      >
                        {item.status}
                      </span>
                    </div>
                    <div className="flex items-center gap-2 text-xs text-ink-muted">
                      <span className="font-semibold text-gold-ink">
                        {"★".repeat(item.rating)}
                        {"☆".repeat(5 - item.rating)}
                      </span>
                      <span>· {item.category}</span>
                      <span>· {item.created_at_ist} IST</span>
                    </div>
                    <p className="text-xs text-ink">{item.message}</p>
                    {item.admin_note && (
                      <div className="rounded-lg bg-surface border border-line px-2.5 py-1.5 text-xs text-ink-muted">
                        <strong className="text-ink">Admin Note:</strong> {item.admin_note}
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
