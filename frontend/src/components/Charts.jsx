import { BarChart3 } from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useTheme } from "../context/ThemeContext";

const URGENCY_COLORS = {
  critical: "#EF4444",
  high: "#DC2626",
  medium: "#F59E0B",
  low: "#22C55E",
};

const SLA_COLORS = {
  on_track: "#22C55E",
  approaching: "#F59E0B",
  overdue: "#EF4444",
  resolved: "#20B8C0",
  no_sla: "#94A3B8",
};

function useChartPalette() {
  const { isDark } = useTheme();
  return {
    isDark,
    gridStroke: isDark ? "#283A58" : "#DDE3EB",
    axisFill: isDark ? "#94A3B8" : "#5C6B80",
    navyStroke: isDark ? "#CBD5E1" : "#101B2D",
    pieStroke: isDark ? "#101B2D" : "#FFFFFF",
    tooltipStyle: isDark
      ? {
          backgroundColor: "#101B2D",
          borderColor: "#283A58",
          borderRadius: "0.75rem",
          color: "#F7F8FA",
          boxShadow: "0 10px 28px rgba(6, 12, 22, 0.7)",
          fontSize: "12px",
        }
      : {
          backgroundColor: "#FFFFFF",
          borderColor: "#DDE3EB",
          borderRadius: "0.75rem",
          color: "#101B2D",
          boxShadow: "0 8px 24px rgba(16, 27, 45, 0.1)",
          fontSize: "12px",
        },
  };
}

export function ChartCard({ title, subtitle, headerRight, children, emptyMessage }) {
  return (
    <div className="me-card rounded-xl p-5 flex flex-col">
      <div className="mb-4 flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="text-sm font-semibold text-ink">{title}</h3>
          {subtitle && <p className="mt-0.5 text-xs text-ink-muted">{subtitle}</p>}
        </div>
        {headerRight && <div className="shrink-0">{headerRight}</div>}
      </div>
      {children ? (
        <div className="flex-1 min-h-[220px]">{children}</div>
      ) : (
        <div className="flex-1 min-h-[180px] rounded-lg border border-dashed border-line bg-canvas flex flex-col items-center justify-center p-4 text-center">
          <BarChart3 className="h-5 w-5 text-[#20B8C0]" />
          <p className="mt-2 text-xs text-ink-muted max-w-xs">
            {emptyMessage || "Chart data will render here once backend records exist."}
          </p>
        </div>
      )}
    </div>
  );
}

export function EmailVolumeChart({ data }) {
  const { gridStroke, axisFill, navyStroke, tooltipStyle } = useChartPalette();
  if (!data || data.length === 0) return null;
  return (
    <ResponsiveContainer width="100%" height={240}>
      <AreaChart data={data} margin={{ top: 10, right: 12, left: -16, bottom: 0 }}>
        <defs>
          <linearGradient id="mpTealFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#20B8C0" stopOpacity={0.28} />
            <stop offset="95%" stopColor="#20B8C0" stopOpacity={0.02} />
          </linearGradient>
          <linearGradient id="mpNavyFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor={navyStroke} stopOpacity={0.16} />
            <stop offset="95%" stopColor={navyStroke} stopOpacity={0.02} />
          </linearGradient>
        </defs>
        <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} vertical={false} />
        <XAxis dataKey="date" tick={{ fontSize: 11, fill: axisFill }} axisLine={false} tickLine={false} />
        <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: axisFill }} axisLine={false} tickLine={false} />
        <Tooltip contentStyle={tooltipStyle} />
        <Area
          type="monotone"
          dataKey="email_count"
          name="Emails"
          stroke="#20B8C0"
          fill="url(#mpTealFill)"
          strokeWidth={2.2}
        />
        <Area
          type="monotone"
          dataKey="ticket_count"
          name="Tickets"
          stroke={navyStroke}
          fill="url(#mpNavyFill)"
          strokeWidth={2}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function CategoryBreakdownBars({ data }) {
  if (!data || data.every((d) => d.ticket_count === 0 && d.email_count === 0)) {
    return null;
  }
  const maxEmails = Math.max(1, ...data.map((d) => d.email_count || 0));
  return (
    <div className="space-y-3.5 pt-1">
      {data.map((row) => {
        const pct = Math.round(((row.email_count || 0) / maxEmails) * 100);
        return (
          <div key={row.category} className="space-y-1.5">
            <div className="flex items-center justify-between text-xs gap-2">
              <span className="font-medium text-ink truncate">{row.label}</span>
              <span className="text-ink-muted tabular-nums shrink-0">
                <strong className="text-ink">{row.email_count}</strong> emails ·{" "}
                <span className="text-ice font-medium">{row.ticket_count}</span> tickets
              </span>
            </div>
            <div className="h-2 w-full rounded-full bg-surface-muted overflow-hidden">
              <div
                className="h-full rounded-full bg-[#20B8C0] transition-all"
                style={{ width: `${row.email_count > 0 ? Math.max(6, pct) : 0}%` }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function CategoryDistributionChart({ data }) {
  const { gridStroke, axisFill, navyStroke, tooltipStyle } = useChartPalette();
  if (!data || data.every((d) => d.ticket_count === 0 && d.email_count === 0)) {
    return null;
  }
  return (
    <ResponsiveContainer width="100%" height={230}>
      <BarChart data={data} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} vertical={false} />
        <XAxis dataKey="label" tick={{ fontSize: 11, fill: axisFill }} axisLine={false} tickLine={false} />
        <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: axisFill }} axisLine={false} tickLine={false} />
        <Tooltip contentStyle={tooltipStyle} />
        <Bar dataKey="email_count" name="Emails" fill={navyStroke} radius={[4, 4, 0, 0]} />
        <Bar dataKey="ticket_count" name="Tickets" fill="#20B8C0" radius={[4, 4, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function UrgencyDistributionChart({ data }) {
  const { pieStroke, tooltipStyle } = useChartPalette();
  const nonZero = (data || []).filter((d) => d.ticket_count > 0);
  if (nonZero.length === 0) return null;
  const totalTickets = nonZero.reduce((acc, item) => acc + (item.ticket_count || 0), 0);

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 items-center gap-4">
      <div className="relative h-[210px]">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={nonZero}
              dataKey="ticket_count"
              nameKey="label"
              cx="50%"
              cy="50%"
              innerRadius={58}
              outerRadius={84}
              paddingAngle={3}
              stroke={pieStroke}
              strokeWidth={2}
            >
              {nonZero.map((entry) => (
                <Cell
                  key={entry.urgency}
                  fill={URGENCY_COLORS[entry.urgency] || "#64748B"}
                />
              ))}
            </Pie>
            <Tooltip contentStyle={tooltipStyle} />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
          <div className="text-2xl font-semibold text-ink tabular-nums leading-none">
            {totalTickets}
          </div>
          <div className="mt-1 text-[11px] text-ink-muted">Tickets</div>
        </div>
      </div>

      <div className="space-y-2.5">
        {(data || []).map((entry) => {
          const pct =
            totalTickets > 0 ? Math.round(((entry.ticket_count || 0) / totalTickets) * 100) : 0;
          const color = URGENCY_COLORS[entry.urgency] || "#64748B";
          return (
            <div
              key={entry.urgency}
              className="flex items-center justify-between gap-2 rounded-lg border border-line bg-canvas px-3 py-2 text-xs"
            >
              <div className="flex items-center gap-2 min-w-0">
                <span
                  className="h-2.5 w-2.5 rounded-full shrink-0"
                  style={{ backgroundColor: color }}
                />
                <span className="font-medium text-ink">{entry.label}</span>
              </div>
              <div className="tabular-nums text-ink-muted shrink-0">
                <strong className="text-ink">{entry.ticket_count}</strong>{" "}
                <span className="text-[11px]">({pct}%)</span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function SlaPerformanceChart({ data }) {
  const { gridStroke, axisFill, tooltipStyle } = useChartPalette();
  if (!data || data.every((d) => d.count === 0)) return null;
  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={data} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} vertical={false} />
        <XAxis dataKey="label" tick={{ fontSize: 11, fill: axisFill }} axisLine={false} tickLine={false} />
        <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: axisFill }} axisLine={false} tickLine={false} />
        <Tooltip contentStyle={tooltipStyle} />
        <Bar dataKey="count" name="Tickets" radius={[4, 4, 0, 0]}>
          {data.map((entry) => (
            <Cell
              key={entry.sla_status}
              fill={SLA_COLORS[entry.sla_status] || "#64748B"}
            />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
