export function StatCard({ label, value, hint, icon: Icon, accent = "cyan", loading = false }) {
  const accentMap = {
    cyan: "bg-cyan-50 text-cyan-700 border-cyan-100",
    teal: "bg-teal-50 text-teal-700 border-teal-100",
    amber: "bg-amber-50 text-amber-700 border-amber-100",
    rose: "bg-rose-50 text-rose-700 border-rose-100",
    slate: "bg-slate-100 text-slate-700 border-slate-200",
  };

  return (
    <div className="rounded-xl bg-white border border-slate-200/90 p-5 shadow-sm hover:shadow-md transition-shadow">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="text-xs font-medium uppercase tracking-wider text-slate-500">
            {label}
          </div>
          {loading ? (
            <div className="mt-2 h-8 w-20 rounded bg-slate-100 animate-pulse" />
          ) : (
            <div className="mt-2 text-2xl font-semibold text-slate-900 tabular-nums">
              {value ?? "—"}
            </div>
          )}
          {hint && <div className="mt-1.5 text-xs text-slate-500">{hint}</div>}
        </div>
        {Icon && (
          <div
            className={`h-10 w-10 rounded-lg border flex items-center justify-center shrink-0 ${
              accentMap[accent] || accentMap.cyan
            }`}
          >
            <Icon className="h-5 w-5" />
          </div>
        )}
      </div>
    </div>
  );
}
