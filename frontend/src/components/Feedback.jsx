import { AlertTriangle, CheckCircle2, Info, Loader2, RefreshCw, X } from "lucide-react";

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="me-navy-panel rounded-xl px-5 py-4 sm:px-6 sm:py-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between mb-6 border-l-4 border-l-[#20B8C0]">
      <div className="min-w-0">
        <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-white break-words">
          {title}
        </h1>
        {subtitle && <p className="mt-1 text-sm text-slate-300">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2.5 shrink-0">{actions}</div>}
    </div>
  );
}

export function LoadingState({ message = "Loading data...", rows = 3 }) {
  return (
    <div
      className="me-card rounded-xl p-6 space-y-4"
      role="status"
      aria-live="polite"
    >
      <div className="flex items-center gap-2.5 text-sm font-medium text-ink-muted">
        <Loader2 className="h-4 w-4 animate-spin text-[#20B8C0]" />
        <span>{message}</span>
      </div>
      <div className="space-y-2.5 animate-pulse">
        {Array.from({ length: rows }).map((_, idx) => (
          <div key={idx} className="h-4 rounded-md bg-surface-muted w-full" />
        ))}
      </div>
    </div>
  );
}

export function EmptyState({ icon: Icon = Info, title, description, action }) {
  return (
    <div className="me-card rounded-xl border-dashed p-8 text-center">
      <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-full bg-sage text-[#20B8C0] border border-[#20B8C0]/30">
        <Icon className="h-5 w-5" />
      </div>
      <h3 className="mt-3 text-base font-semibold text-ink">{title}</h3>
      {description && (
        <p className="mx-auto mt-1.5 max-w-md text-sm text-ink-muted">{description}</p>
      )}
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  );
}

export function ErrorState({ title = "Something went wrong", message, onRetry }) {
  return (
    <div
      className="rounded-xl border border-terracotta/35 bg-terracotta-soft p-5 text-terracotta-ink shadow-sm"
      role="alert"
    >
      <div className="flex items-start gap-3">
        <AlertTriangle className="h-5 w-5 text-terracotta-ink shrink-0 mt-0.5" />
        <div className="flex-1 min-w-0">
          <h3 className="text-sm font-semibold">{title}</h3>
          {message && <p className="mt-1 text-sm break-words">{message}</p>}
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="mt-3 inline-flex items-center gap-1.5 rounded-lg bg-surface border border-terracotta/35 px-3 py-1.5 text-xs font-medium text-terracotta-ink hover:bg-canvas transition-colors"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              <span>Try again</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  destructive = false,
  onConfirm,
  onCancel,
}) {
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#101B2D]/55 backdrop-blur-sm p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-dialog-title"
    >
      <div className="w-full max-w-md rounded-xl bg-surface border border-line shadow-xl p-6">
        <h2 id="confirm-dialog-title" className="text-base font-semibold text-ink">
          {title}
        </h2>
        {description && <p className="mt-2 text-sm text-ink-muted">{description}</p>}
        <div className="mt-5 flex justify-end gap-2.5">
          <button
            type="button"
            onClick={onCancel}
            className="rounded-lg border border-line bg-surface px-3.5 py-2 text-sm font-medium text-ink hover:bg-surface-muted transition-colors"
          >
            {cancelLabel}
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className={`rounded-lg px-3.5 py-2 text-sm font-medium text-white transition-all ${
              destructive
                ? "bg-[#EF4444] hover:bg-[#DC2626]"
                : "me-primary-glow"
            }`}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}

export function ToastList({ toasts, onDismiss }) {
  if (!toasts.length) return null;

  return (
    <div
      className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 w-full max-w-sm pointer-events-none px-4 sm:px-0"
      aria-live="polite"
    >
      {toasts.map((toast) => {
        const isError = toast.type === "error";
        const Icon = isError ? AlertTriangle : CheckCircle2;
        return (
          <div
            key={toast.id}
              className={`pointer-events-auto flex items-start gap-2.5 rounded-xl border p-3.5 shadow-lg text-sm ${
              isError
                ? "bg-terracotta-soft border-terracotta/40 text-terracotta-ink"
                : "bg-surface border-[#20B8C0]/40 text-ink"
            }`}
          >
            <Icon
              className={`h-4 w-4 shrink-0 mt-0.5 ${
                isError ? "text-terracotta-ink" : "text-[#20B8C0]"
              }`}
            />
            <div className="flex-1 min-w-0">
              {toast.title && <div className="font-semibold">{toast.title}</div>}
              {toast.message && <div className="text-xs text-ink-muted mt-0.5">{toast.message}</div>}
            </div>
            <button
              type="button"
              onClick={() => onDismiss(toast.id)}
              aria-label="Dismiss notification"
              className="rounded p-0.5 text-ink-muted hover:text-ink"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
