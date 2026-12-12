import { useCallback, useEffect, useState } from "react";
import { Clock, FastForward, Loader2, RotateCcw } from "lucide-react";
import {
  advanceSlaSimulation,
  fetchSlaSimulationStatus,
  resetSlaSimulation,
} from "../services/api";

function formatSimTime(istStr) {
  if (!istStr) return "";
  try {
    return new Intl.DateTimeFormat("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    }).format(new Date(istStr));
  } catch {
    return istStr;
  }
}

export function SimulationBanner({ onSimulated, onNotify }) {
  const [sim, setSim] = useState(null);
  const [busy, setBusy] = useState(false);

  const loadSim = useCallback(async () => {
    try {
      const data = await fetchSlaSimulationStatus();
      setSim(data);
    } catch {
      // Keep clean fallback if unready.
    }
  }, []);

  useEffect(() => {
    loadSim();
  }, [loadSim]);

  async function handleAdvance(hours = 4) {
    setBusy(true);
    try {
      const res = await advanceSlaSimulation(hours);
      setSim(res);
      await onSimulated?.();
      onNotify?.({
        type: "success",
        title: `Simulated clock +${res.offset_hours}h`,
        message: `${res.approaching_count} approaching, ${res.overdue_count} overdue, ${res.escalated_count} escalated (live DB timestamps untouched).`,
      });
    } catch (err) {
      onNotify?.({
        type: "error",
        title: "Simulation failed",
        message: err.message || "Could not advance SLA clock.",
      });
    } finally {
      setBusy(false);
    }
  }

  async function handleReset() {
    setBusy(true);
    try {
      const res = await resetSlaSimulation();
      setSim(res);
      await onSimulated?.();
      onNotify?.({
        type: "success",
        title: "Returned to Live Clock",
        message: "SLA countdowns restored to real current time.",
      });
    } catch (err) {
      onNotify?.({
        type: "error",
        title: "Reset failed",
        message: err.message || "Could not reset simulation clock.",
      });
    } finally {
      setBusy(false);
    }
  }

  const active = Boolean(sim?.simulation_active);

  return (
    <div
      className={`rounded-xl border px-4 py-3 flex flex-wrap items-center justify-between gap-3 ${
        active
          ? "border-gold bg-gold-soft/75 text-gold-ink"
          : "me-card text-ink"
      }`}
    >
      <div className="flex items-start sm:items-center gap-2.5 text-xs">
        <Clock className={`h-4 w-4 shrink-0 ${active ? "text-gold-ink" : "text-[#20B8C0]"}`} />
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold">
              {active
                ? `SLA Simulation Mode (+${sim.offset_hours} Hours Ahead)`
                : "Live SLA Operation Clock"}
            </span>
            {sim?.effective_now_ist && (
              <span className="rounded bg-surface/80 border border-line px-2 py-0.5 font-mono text-[11px] text-ink tabular-nums">
                {formatSimTime(sim.effective_now_ist)} IST
              </span>
            )}
          </div>
          <p className="text-[11px] opacity-85 mt-0.5">
            {active
              ? `Previewing 75% warnings (${sim.approaching_count}) and SLA breaches (${sim.overdue_count}) without altering real Gmail or ticket timestamps.`
              : "Advance simulated time by +4 Hours to inspect approaching SLA warnings, automatic escalation, and breaches safely."}
          </p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={() => handleAdvance(4)}
          className="inline-flex items-center gap-1.5 rounded-lg me-primary-glow px-3.5 py-1.5 text-xs font-medium text-white disabled:opacity-60 transition-all"
        >
          {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FastForward className="h-3.5 w-3.5" />}
          <span>+4 Hours</span>
        </button>

        {active && (
          <button
            type="button"
            disabled={busy}
            onClick={handleReset}
            className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-1.5 text-xs font-medium text-ink hover:border-terracotta disabled:opacity-60 transition-colors"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span>Reset Live Clock</span>
          </button>
        )}
      </div>
    </div>
  );
}
