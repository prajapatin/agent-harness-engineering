import { useEffect, useState } from "react";
import { api, type FactoryStatus, type SensorReading } from "@/lib/api";
import { cn } from "@/lib/utils";
import {
  Activity,
  Thermometer,
  Gauge,
  Droplets,
  RefreshCw,
} from "lucide-react";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";

const SENSOR_ICONS: Record<string, typeof Thermometer> = {
  temperature: Thermometer,
  vibration: Activity,
  pressure: Gauge,
  humidity: Droplets,
};

const HEALTH_STYLES: Record<string, { bg: string; text: string; dot: string }> = {
  healthy: { bg: "bg-emerald-50", text: "text-emerald-700", dot: "bg-emerald-500" },
  warning: { bg: "bg-amber-50", text: "text-amber-700", dot: "bg-amber-500" },
  critical: { bg: "bg-red-50", text: "text-red-700", dot: "bg-red-500" },
  unknown: { bg: "bg-slate-50", text: "text-slate-700", dot: "bg-slate-400" },
};

export default function DashboardPage() {
  const [status, setStatus] = useState<FactoryStatus | null>(null);
  const [history, setHistory] = useState<SensorReading[]>([]);
  const [loading, setLoading] = useState(true);

  const fetchData = async () => {
    try {
      const [s, h] = await Promise.all([api.getStatus(), api.getSensorHistory()]);
      setStatus(s);
      setHistory(h.readings);
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full">
        <RefreshCw className="h-6 w-6 animate-spin text-slate-400" />
      </div>
    );
  }

  const machines = status?.machines ?? {};

  // Build chart data grouped by sensor type.
  // Readings within the same batch share the same second but differ in
  // microseconds, so we truncate to seconds to align machines on one point.
  const sensorTypes = [...new Set(history.map((r) => r.sensor_name))];
  const chartDataBySensor: Record<string, Record<string, unknown>[]> = {};

  for (const sensor of sensorTypes) {
    const sensorReadings = history.filter((r) => r.sensor_name === sensor);
    const machineIds = [...new Set(sensorReadings.map((r) => r.machine_id))];

    // Truncate timestamp to seconds for grouping
    const truncate = (ts: string) => ts.replace(/\.\d+.*$/, "");
    const buckets = [...new Set(sensorReadings.map((r) => truncate(r.timestamp)))].sort();

    chartDataBySensor[sensor] = buckets.map((bucket) => {
      const point: Record<string, unknown> = {
        time: bucket.split("T")[1]?.slice(0, 8) ?? bucket,
      };
      for (const mid of machineIds) {
        const reading = sensorReadings.find(
          (r) => truncate(r.timestamp) === bucket && r.machine_id === mid
        );
        point[mid] = reading?.value ?? null;
      }
      return point;
    });
  }

  const CHART_COLORS = ["#2563eb", "#7c3aed", "#0891b2", "#059669"];

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold text-slate-900">Machine Status Overview</h2>
        <button
          onClick={fetchData}
          className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-slate-600 bg-white border border-slate-200 rounded-lg hover:bg-slate-50 transition-colors"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {/* Machine cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
        {Object.entries(machines).map(([machineId, mdata]) => {
          const style = HEALTH_STYLES[mdata.health] ?? HEALTH_STYLES.unknown;
          return (
            <div
              key={machineId}
              className={cn("rounded-xl border p-4 space-y-3", style.bg, "border-transparent")}
            >
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-900">{machineId}</span>
                <span
                  className={cn(
                    "inline-flex items-center gap-1.5 text-xs font-medium px-2 py-0.5 rounded-full",
                    style.text,
                    style.bg
                  )}
                >
                  <span className={cn("h-1.5 w-1.5 rounded-full", style.dot)} />
                  {mdata.health.toUpperCase()}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-2">
                {Object.entries(mdata.sensors).map(([sensorName, sensorData]) => {
                  const Icon = SENSOR_ICONS[sensorName] ?? Activity;
                  return (
                    <div key={sensorName} className="bg-white/70 rounded-lg p-2">
                      <div className="flex items-center gap-1 text-xs text-slate-500 mb-0.5">
                        <Icon className="h-3 w-3" />
                        {sensorName}
                      </div>
                      <div className="text-sm font-semibold text-slate-900">
                        {sensorData.value.toFixed(1)}{" "}
                        <span className="text-xs font-normal text-slate-500">
                          {sensorData.unit}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>

              {mdata.recent_anomalies > 0 && (
                <div className="text-xs text-amber-700 font-medium">
                  {mdata.recent_anomalies} recent anomalies
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Sensor history charts */}
      {sensorTypes.length > 0 && (
        <div className="space-y-4">
          <h3 className="text-lg font-semibold text-slate-900">Sensor History</h3>
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
            {sensorTypes.map((sensor) => {
              const data = chartDataBySensor[sensor] ?? [];
              const machineIds = Object.keys(data[0] ?? {}).filter((k) => k !== "time");
              return (
                <div key={sensor} className="bg-white rounded-xl border border-slate-200 p-4">
                  <h4 className="text-sm font-medium text-slate-700 mb-3 capitalize">
                    {sensor}
                  </h4>
                  <ResponsiveContainer width="100%" height={200}>
                    <LineChart data={data}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="time" tick={{ fontSize: 10 }} />
                      <YAxis tick={{ fontSize: 10 }} />
                      <Tooltip />
                      <Legend />
                      {machineIds.map((mid, i) => (
                        <Line
                          key={mid}
                          type="monotone"
                          dataKey={mid}
                          stroke={CHART_COLORS[i % CHART_COLORS.length]}
                          strokeWidth={2}
                          dot={false}
                        />
                      ))}
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
