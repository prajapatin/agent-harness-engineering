import { useEffect, useState } from "react";
import { api, type AlertsData, type Alert } from "@/lib/api";
import { cn } from "@/lib/utils";
import { AlertTriangle, Bell, CheckCircle, RefreshCw } from "lucide-react";

const SEVERITY_STYLES: Record<string, { bg: string; text: string; icon: string }> = {
  emergency: { bg: "bg-red-50 border-red-200", text: "text-red-700", icon: "text-red-500" },
  critical: { bg: "bg-red-50 border-red-200", text: "text-red-700", icon: "text-red-500" },
  warning: { bg: "bg-amber-50 border-amber-200", text: "text-amber-700", icon: "text-amber-500" },
  info: { bg: "bg-blue-50 border-blue-200", text: "text-blue-700", icon: "text-blue-500" },
};

export default function AlertsPage() {
  const [data, setData] = useState<AlertsData | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchData = async () => {
    try {
      setData(await api.getAlerts());
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  const handleAcknowledge = async (alertId: string) => {
    try {
      await api.acknowledgeAlert(alertId);
      fetchData();
    } catch {
      // ignore
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full">
        <RefreshCw className="h-6 w-6 animate-spin text-slate-400" />
      </div>
    );
  }

  const summary = data?.summary;
  const alerts = data?.alerts ?? [];

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold text-slate-900">Alert Feed</h2>
        <button
          onClick={fetchData}
          className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-slate-600 bg-white border border-slate-200 rounded-lg hover:bg-slate-50 transition-colors"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {/* Summary metrics */}
      {summary && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <div className="text-xs text-slate-500">Total Alerts</div>
            <div className="text-2xl font-bold text-slate-900 mt-1">{summary.total_alerts}</div>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <div className="text-xs text-slate-500">Active</div>
            <div className="text-2xl font-bold text-slate-900 mt-1">{summary.active_alerts}</div>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <div className="text-xs text-slate-500">Critical</div>
            <div className="text-2xl font-bold text-red-600 mt-1">
              {(summary.by_severity?.critical ?? 0) + (summary.by_severity?.emergency ?? 0)}
            </div>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <div className="text-xs text-slate-500">Warnings</div>
            <div className="text-2xl font-bold text-amber-600 mt-1">
              {summary.by_severity?.warning ?? 0}
            </div>
          </div>
        </div>
      )}

      {/* Alert list */}
      {alerts.length > 0 ? (
        <div className="space-y-3">
          {[...alerts].reverse().map((alert: Alert) => {
            const style = SEVERITY_STYLES[alert.severity] ?? SEVERITY_STYLES.info;
            return (
              <div
                key={alert.id}
                className={cn("rounded-xl border p-4 space-y-2", style.bg)}
              >
                <div className="flex items-start justify-between">
                  <div className="flex items-center gap-2">
                    <AlertTriangle className={cn("h-4 w-4", style.icon)} />
                    <span className={cn("text-xs font-semibold uppercase", style.text)}>
                      {alert.severity}
                    </span>
                    <span className="text-sm font-medium text-slate-900">
                      {alert.machine_id}
                    </span>
                  </div>
                  <span className="text-xs text-slate-500">{alert.timestamp}</span>
                </div>
                <p className="text-sm text-slate-700">{alert.message}</p>
                <p className="text-xs text-slate-500">
                  <span className="font-medium">Action:</span> {alert.recommended_action}
                </p>
                {alert.acknowledged ? (
                  <div className="flex items-center gap-1 text-xs text-emerald-600">
                    <CheckCircle className="h-3.5 w-3.5" />
                    Acknowledged
                  </div>
                ) : (
                  <button
                    onClick={() => handleAcknowledge(alert.id)}
                    className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-600 bg-white border border-slate-200 rounded-lg hover:bg-slate-50 transition-colors"
                  >
                    <Bell className="h-3 w-3" />
                    Acknowledge
                  </button>
                )}
              </div>
            );
          })}
        </div>
      ) : (
        <div className="text-center py-12 text-slate-500">
          <AlertTriangle className="h-8 w-8 mx-auto text-slate-300 mb-2" />
          <p className="text-sm">No active alerts. The factory is running smoothly.</p>
        </div>
      )}
    </div>
  );
}
