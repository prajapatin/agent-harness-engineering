import { useEffect, useState } from "react";
import { api, type MaintenanceData } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Wrench, RefreshCw, AlertTriangle } from "lucide-react";

const PRIORITY_STYLES: Record<string, { dot: string; text: string }> = {
  critical: { dot: "bg-red-500", text: "text-red-700" },
  high: { dot: "bg-orange-500", text: "text-orange-700" },
  medium: { dot: "bg-amber-500", text: "text-amber-700" },
  low: { dot: "bg-emerald-500", text: "text-emerald-700" },
};

export default function MaintenancePage() {
  const [data, setData] = useState<MaintenanceData | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchData = async () => {
    try {
      setData(await api.getMaintenance());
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

  const summary = data?.summary;
  const tasks = data?.tasks ?? [];

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold text-slate-900">Maintenance Schedule</h2>
        <button
          onClick={fetchData}
          className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-slate-600 bg-white border border-slate-200 rounded-lg hover:bg-slate-50 transition-colors"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {/* Summary */}
      {summary && (
        <div className="grid grid-cols-3 gap-4">
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <div className="text-xs text-slate-500">Total Tasks</div>
            <div className="text-2xl font-bold text-slate-900 mt-1">{summary.total_tasks}</div>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <div className="text-xs text-slate-500">Scheduled</div>
            <div className="text-2xl font-bold text-blue-600 mt-1">{summary.scheduled}</div>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <div className="text-xs text-slate-500">Completed</div>
            <div className="text-2xl font-bold text-emerald-600 mt-1">{summary.completed}</div>
          </div>
        </div>
      )}

      {/* Task list */}
      {tasks.length > 0 ? (
        <div className="space-y-3">
          {tasks.map((task, i) => {
            const style = PRIORITY_STYLES[task.priority] ?? PRIORITY_STYLES.medium;
            return (
              <div
                key={i}
                className="bg-white rounded-xl border border-slate-200 p-4 space-y-2"
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className={cn("h-2 w-2 rounded-full", style.dot)} />
                    <span className="font-semibold text-sm text-slate-900">
                      {task.machine_id}
                    </span>
                    <span className="text-xs text-slate-500 capitalize">
                      {task.type} maintenance
                    </span>
                  </div>
                  <span className={cn("text-xs font-medium uppercase", style.text)}>
                    {task.priority}
                  </span>
                </div>
                <p className="text-sm text-slate-700">{task.description}</p>
                <div className="flex items-center gap-4 text-xs text-slate-500">
                  <span>Scheduled: {task.scheduled_for}</span>
                  <span>Duration: {task.estimated_duration_hours}h</span>
                </div>
                {task.requires_shutdown && (
                  <div className="flex items-center gap-1 text-xs text-amber-600 font-medium">
                    <AlertTriangle className="h-3 w-3" />
                    Requires machine shutdown
                  </div>
                )}
              </div>
            );
          })}
        </div>
      ) : (
        <div className="text-center py-12 text-slate-500">
          <Wrench className="h-8 w-8 mx-auto text-slate-300 mb-2" />
          <p className="text-sm">No maintenance tasks scheduled.</p>
        </div>
      )}
    </div>
  );
}
