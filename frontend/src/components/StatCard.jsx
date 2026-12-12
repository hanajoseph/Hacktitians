export function StatCard({
  label,
  value,
  hint,
  icon: Icon,
  accent = "forest",
  variant = "navy",
  loading = false,
  live = false,
  visual = null,
}) {
  const isNavy = variant === "navy";

  const accentMapLight = {
    forest: "bg-sage text-ice border-[#20B8C0]/30",
    terracotta: "bg-terracotta-soft text-terracotta-ink border-terracotta/30",
    gold: "bg-gold-soft text-gold-ink border-gold/35",
    green: "bg-priority-green-soft text-priority-green-ink border-priority-green/35",
    muted: "bg-surface-muted text-ink border-line",
  };

  const accentMapNavy = {
    forest: "bg-[#182740] text-[#20B8C0] border-white/10",
    terracotta: "bg-[#2C1620] text-[#F87171] border-[#EF4444]/30",
    gold: "bg-[#292114] text-[#FACC15] border-[#F59E0B]/30",
    green: "bg-[#122923] text-[#4ADE80] border-[#22C55E]/30",
    muted: "bg-[#182740] text-slate-200 border-white/10",
  };

  return (
    <div
      className={`rounded-xl p-5 transition-colors flex flex-col justify-between gap-3 ${
        isNavy
          ? "me-navy-panel hover:border-[#20B8C0]/50"
          : "me-card hover:border-[#20B8C0]/50"
      }`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-2">
            <span
              className={`text-xs font-medium tracking-wide ${
                isNavy ? "text-slate-300" : "text-ink-muted"
              }`}
            >
              {label}
            </span>
            {live && (
              <span
                className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                  isNavy
                    ? "border-[#20B8C0]/45 bg-[#182740] text-[#20B8C0]"
                    : "border-[#20B8C0]/35 bg-sage text-ice"
                }`}
              >
                <span className="h-1.5 w-1.5 rounded-full bg-[#20B8C0]" />
                Live
              </span>
            )}
          </div>
          {loading ? (
            <div
              className={`mt-2 h-8 w-20 rounded animate-pulse ${
                isNavy ? "bg-[#182740]" : "bg-surface-muted"
              }`}
            />
          ) : (
            <div
              className={`mt-2 text-2xl sm:text-[26px] font-semibold tracking-tight tabular-nums leading-none ${
                isNavy ? "text-white" : "text-ink"
              }`}
            >
              {value ?? "—"}
            </div>
          )}
          {hint && (
            <div className={`mt-2 text-xs ${isNavy ? "text-slate-300" : "text-ink-muted"}`}>
              {hint}
            </div>
          )}
        </div>
        {Icon && !live && (
          <div
            className={`h-9 w-9 rounded-lg border flex items-center justify-center shrink-0 ${
              isNavy
                ? accentMapNavy[accent] || accentMapNavy.forest
                : accentMapLight[accent] || accentMapLight.forest
            }`}
          >
            <Icon className="h-4 w-4" />
          </div>
        )}
      </div>

      {!loading && visual && <div className="pt-1">{visual}</div>}
    </div>
  );
}
