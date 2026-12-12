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

const URGENCY_COLORS = {
  critical: "#e11d48",
  high: "#ea580c",
  medium: "#d97706",
  low: "#0d9488",
};

const SLA_COLORS = {
  on_track: "#0d9488",
  approaching: "#f59e0b",
  overdue: "#e11d48",
  resolved: "#0891b2",
  no_sla: "#64748b",
};

export function ChartCard({ title, subtitle, children, emptyMessage }) {
  return (
    <div className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm flex flex-col">
      <div className="mb-4">
        <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
        {subtitle && <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>}
      </div>
      {children ? (
        <div className="flex-1 min-h-[220px]">{children}</div>
      ) : (
        <div className="flex-1 min-h-[180px] rounded-lg border border-dashed border-slate-200 bg-slate-50/70 flex flex-col items-center justify-center p-4 text-center">
          <BarChart3 className="h-5 w-5 text-slate-400" />
          <p className="mt-2 text-xs text-slate-500 max-w-xs">
            {emptyMessage || "Chart data will render here once backend records exist."}
          </p>
        </div>
      )}
    </div>
  );
}

export function EmailVolumeChart({ data }) {
  if (!data || data.length === 0) return null;
  return (
    <ResponsiveContainer width="100%" height={230}>
      <AreaChart data={data} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
        <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#475569" }} />
        <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#475569" }} />
        <Tooltip />
        <Area
          type="monotone"
          dataKey="email_count"
          name="Emails"
          stroke="#0891b2"
          fill="#cffafe"
          strokeWidth={2}
        />
        <Area
          type="monotone"
          dataKey="ticket_count"
          name="Tickets"
          stroke="#0d9488"
          fill="#ccfbf1"
          strokeWidth={2}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function CategoryDistributionChart({ data }) {
  if (!data || data.every((d) => d.ticket_count === 0 && d.email_count === 0)) {
    return null;
  }
  return (
    <ResponsiveContainer width="100%" height={230}>
      <BarChart data={data} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
        <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#475569" }} />
        <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#475569" }} />
        <Tooltip />
        <Bar dataKey="email_count" name="Emails" fill="#06b6d4" radius={[4, 4, 0, 0]} />
        <Bar dataKey="ticket_count" name="Tickets" fill="#0f172a" radius={[4, 4, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function UrgencyDistributionChart({ data }) {
  const nonZero = (data || []).filter((d) => d.ticket_count > 0);
  if (nonZero.length === 0) return null;
  return (
    <ResponsiveContainer width="100%" height={230}>
      <PieChart>
        <Pie
          data={nonZero}
          dataKey="ticket_count"
          nameKey="label"
          cx="50%"
          cy="50%"
          innerRadius={52}
          outerRadius={82}
          paddingAngle={3}
        >
          {nonZero.map((entry) => (
            <Cell
              key={entry.urgency}
              fill={URGENCY_COLORS[entry.urgency] || "#64748b"}
            />
          ))}
        </Pie>
        <Tooltip />
      </PieChart>
    </ResponsiveContainer>
  );
}

export function SlaPerformanceChart({ data }) {
  if (!data || data.every((d) => d.count === 0)) return null;
  return (
    <ResponsiveContainer width="100%" height={230}>
      <BarChart data={data} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
        <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#475569" }} />
        <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#475569" }} />
        <Tooltip />
        <Bar dataKey="count" name="Tickets" radius={[4, 4, 0, 0]}>
          {data.map((entry) => (
            <Cell
              key={entry.sla_status}
              fill={SLA_COLORS[entry.sla_status] || "#475569"}
            />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
