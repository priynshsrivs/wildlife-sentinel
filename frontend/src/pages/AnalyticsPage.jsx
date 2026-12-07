import {
  Flame,
  ShieldAlert,
  Target,
  Activity,
  Eye,
  Radio,
  Volume2,
  Footprints,
} from "lucide-react";
import SectionHeader from "../components/SectionHeader";
import {
  ResponsiveContainer,
  AreaChart,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  Area,
} from "recharts";
import { prettyLabel, severityColor } from "../utils/display";

const SEVERITY_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "MONITORED"];

function Kpi({ icon: Icon, label, value, caption, tone }) {
  return (
    <div className={`glass-panel kpi-tile${tone ? ` kpi-${tone}` : ""}`}>
      <div className="kpi-top">
        <span>{label}</span>
        <Icon size={16} aria-hidden="true" />
      </div>
      <strong>{value}</strong>
      <small>{caption}</small>
    </div>
  );
}

/*
 * Ranked horizontal bars: one hue for magnitude, value labels in text ink,
 * and a native tooltip on each row. Severity bars use the status colors and
 * always carry their label, so color is never the only cue.
 */
function RankedBars({ data, colorFor, empty, unit = "events" }) {
  const rows = Object.entries(data || {})
    .filter(([, value]) => Number(value) > 0)
    .sort((a, b) => b[1] - a[1]);
  if (!rows.length) return <p className="board-empty">{empty}</p>;
  const max = Math.max(...rows.map(([, value]) => value));
  const total = rows.reduce((sum, [, value]) => sum + value, 0);
  return (
    <div className="ranked-bars" role="table">
      {rows.map(([name, value]) => (
        <div
          className="ranked-row"
          role="row"
          key={name}
          title={`${prettyLabel(name)}: ${value} ${unit} (${Math.round((value / total) * 100)}%)`}
        >
          <span role="cell" className="ranked-label">
            {prettyLabel(name)}
          </span>
          <span role="cell" className="ranked-track">
            <span
              style={{
                width: `${Math.max(3, (value / max) * 100)}%`,
                background: colorFor ? colorFor(name) : undefined,
              }}
            />
          </span>
          <span role="cell" className="ranked-value">
            {value}
          </span>
        </div>
      ))}
    </div>
  );
}

function ChartTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="chart-tooltip">
      <small>
        {label}:00 – {label}:59
      </small>
      <strong>
        {payload[0].value} {payload[0].value === 1 ? "event" : "events"}
      </strong>
    </div>
  );
}

export default function AnalyticsPage({ analytics, hourlyData, stats }) {
  const severity = analytics?.threat_severity_distribution || {};
  const orderedSeverity = Object.fromEntries(
    SEVERITY_ORDER.filter((level) => severity[level]).map((level) => [
      level,
      severity[level],
    ]),
  );
  const peak = hourlyData.reduce(
    (best, row) => (row.intrusions > (best?.intrusions || 0) ? row : best),
    null,
  );
  const target = analytics?.most_frequent_target;
  return (
    <div className="analytics-page">
      {!analytics && (
        <p className="read-only-note">
          Analytics are not available from the backend right now.
        </p>
      )}
      <div className="dashboard-grid metrics-grid">
        <Kpi
          icon={Flame}
          label="Critical incidents"
          value={stats.critical_intrusions ?? 0}
          caption={stats.critical_intrusions ? "Need field review" : "None recorded"}
          tone={stats.critical_intrusions ? "danger" : undefined}
        />
        <Kpi
          icon={ShieldAlert}
          label="High threats"
          value={stats.high_threats ?? 0}
          caption="Vehicles, gunshots, chainsaws"
        />
        <Kpi
          icon={Footprints}
          label="Wildlife sightings"
          value={stats.wildlife_sightings ?? 0}
          caption="Monitored, no threat"
        />
        <Kpi
          icon={Target}
          label="Most frequent target"
          value={target && target !== "N/A" ? prettyLabel(target) : "—"}
          caption={peak ? `Busiest hour ${peak.hour}:00` : "No activity yet"}
        />
      </div>

      <div className="glass-panel chart-panel">
        <SectionHeader
          title="Activity by hour of day"
          subtitle="Recorded incidents per hour, all severities"
          icon={<Activity size={18} />}
        />
        <div className="chart-frame" style={{ height: 280 }}>
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={hourlyData} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
              <defs>
                <linearGradient id="sentinelGreen" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#4ade80" stopOpacity={0.28} />
                  <stop offset="95%" stopColor="#4ade80" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid vertical={false} stroke="rgba(255,255,255,.06)" />
              <XAxis
                dataKey="hour"
                stroke="#6b7f74"
                fontSize={11}
                tickLine={false}
                axisLine={false}
                interval={2}
              />
              <YAxis
                stroke="#6b7f74"
                fontSize={11}
                tickLine={false}
                axisLine={false}
                allowDecimals={false}
              />
              <Tooltip
                content={<ChartTooltip />}
                cursor={{ stroke: "rgba(255,255,255,.25)", strokeWidth: 1 }}
              />
              <Area
                type="monotone"
                dataKey="intrusions"
                stroke="#4ade80"
                strokeWidth={2}
                fill="url(#sentinelGreen)"
                activeDot={{ r: 5, stroke: "#0d1712", strokeWidth: 2 }}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="analytics-grid">
        <div className="glass-panel chart-panel">
          <SectionHeader
            title="Severity"
            subtitle="Incidents by threat level"
            icon={<ShieldAlert size={18} />}
          />
          <RankedBars
            data={orderedSeverity}
            colorFor={severityColor}
            empty="No incidents recorded yet."
          />
        </div>
        <div className="glass-panel chart-panel">
          <SectionHeader
            title="Sensing modality"
            subtitle="Which sensors produced each incident"
            icon={<Radio size={18} />}
          />
          <RankedBars
            data={analytics?.modality_distribution}
            empty="No modality data yet."
          />
        </div>
        <div className="glass-panel chart-panel">
          <SectionHeader
            title="Species observed"
            subtitle="Wildlife detections by species"
            icon={<Eye size={18} />}
          />
          <RankedBars
            data={analytics?.species_distribution}
            unit="detections"
            empty="No wildlife detected yet."
          />
        </div>
        <div className="glass-panel chart-panel">
          <SectionHeader
            title="Threat signals"
            subtitle="People, vehicles and acoustic events"
            icon={<Volume2 size={18} />}
          />
          <RankedBars
            data={{
              ...(analytics?.threat_object_distribution || {}),
              ...(analytics?.audio_event_distribution || {}),
            }}
            colorFor={() => "#f59e0b"}
            unit="detections"
            empty="No threat signals recorded yet."
          />
        </div>
      </div>
    </div>
  );
}
