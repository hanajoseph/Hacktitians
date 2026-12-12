import { AlertTriangle, CheckCircle2, Info, Loader2, RefreshCw, X } from "lucide-react";

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between mb-6">
      <div className="min-w-0">
        <h1 className="text-2xl font-semibold tracking-tight text-ink break-words">
          {title}
        </h1>
        {subtitle && <p className="mt-1 text-sm text-ink-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2.5 shrink-0">{actions}</div>}
    </div>
  );
}

export function LoadingState({ message = "Loading data...", rows = 3 }) {
  return (
    <div className="rounded-xl border border-electric/20 bg-surface p-6 shadow-[0_8px_24px_rgba(3,9,22,0.55)] space-y-4"
      role="status"
      aria-live="polite"
    >
      <div className="flex items-center gap-2.5 text-sm font-medium text-ink-muted">
        <Loader2 className="h-4 w-4 animate-spin text-forest" />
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
    <div className="rounded-xl border border-dashed border-electric/25 bg-surface p-8 text-center shadow-[0_8px_24px_rgba(3,9,22,0.55)]">
      <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-full bg-royal/20 text-neon border border-electric/35 shadow-[0_0_12px_rgba(22,139,255,0.22)]">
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
      className="rounded-xl border border-[#EF4444]/40 bg-[#EF4444]/10 p-5 text-[#EF4444] shadow-sm"
      role="alert"
    >
      <div className="flex items-start gap-3">
        <AlertTriangle className="h-5 w-5 text-[#EF4444] shrink-0 mt-0.5" />
        <div className="flex-1 min-w-0">
          <h3 className="text-sm font-semibold text-ink">{title}</h3>
          {message && <p className="mt-1 text-sm break-words">{message}</p>}
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="mt-3 inline-flex items-center gap-1.5 rounded-lg bg-surface border border-[#EF4444]/40 px-3 py-1.5 text-xs font-medium text-ink hover:bg-surface-muted transition-colors"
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
      className="fixed inset-0 z-50 flex items-center justify-center bg-canvas/80 backdrop-blur-sm p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-dialog-title"
    >
      <div className="w-full max-w-md rounded-xl bg-surface border border-electric/35 shadow-[0_16px_40px_rgba(3,9,22,0.85)] p-6">
        <h2 id="confirm-dialog-title" className="text-base font-semibold text-ink">
          {title}
        </h2>
        {description && <p className="mt-2 text-sm text-ink-muted">{description}</p>}
        <div className="mt-5 flex justify-end gap-2.5">
          <button
            type="button"
            onClick={onCancel}
            className="rounded-lg border border-line bg-nav px-3.5 py-2 text-sm font-medium text-ink hover:bg-surface-muted transition-colors"
          >
            {cancelLabel}
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className={`rounded-lg px-3.5 py-2 text-sm font-medium text-ink transition-all ${
              destructive
                ? "bg-[#EF4444] hover:bg-[#DC2626]"
                : "bg-royal hover:bg-electric me-primary-glow"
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
            className={`pointer-events-auto flex items-start gap-2.5 rounded-xl border p-3.5 shadow-[0_12px_28px_rgba(3,9,22,0.75)] text-sm ${
              isError
                ? "bg-[#2B1220] border-[#EF4444]/45 text-[#EF4444]"
                : "bg-surface border-electric/45 text-ink"
            }`}
          >
            <Icon
              className={`h-4 w-4 shrink-0 mt-0.5 ${
                isError ? "text-[#EF4444]" : "text-neon"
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
