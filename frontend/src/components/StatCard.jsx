export function StatCard({
  label,
  value,
  hint,
  icon: Icon,
  accent = "forest",
  loading = false,
  live = false,
  visual = null,
}) {
  const accentMap = {
    forest: "bg-royal/20 text-neon border-electric/35 shadow-[0_0_12px_rgba(22,139,255,0.2)]",
    terracotta: "bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/35",
    gold: "bg-[#FACC15]/15 text-[#FACC15] border-[#FACC15]/35",
    green: "bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/35",
    muted: "bg-nav text-ice border-line",
  };

  return (
    <div className="me-card rounded-xl p-5 hover:border-electric/45 transition-all flex flex-col justify-between gap-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium tracking-wide text-ink-muted">{label}</span>
            {live && (
              <span className="inline-flex items-center gap-1 rounded-full border border-[#22C55E]/35 bg-[#22C55E]/12 px-2 py-0.5 text-[10px] font-medium text-[#22C55E]">
                <span className="h-1.5 w-1.5 rounded-full bg-[#22C55E]" />
                Live
              </span>
            )}
          </div>
          {loading ? (
            <div className="mt-2 h-8 w-20 rounded bg-surface-muted animate-pulse" />
          ) : (
            <div className="mt-2 text-2xl sm:text-[26px] font-semibold tracking-tight text-ink tabular-nums leading-none">
              {value ?? "—"}
            </div>
          )}
          {hint && <div className="mt-2 text-xs text-ink-muted">{hint}</div>}
        </div>
        {Icon && !live && (
          <div
            className={`h-9 w-9 rounded-lg border flex items-center justify-center shrink-0 ${
              accentMap[accent] || accentMap.forest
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
