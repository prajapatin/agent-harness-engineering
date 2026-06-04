import { Routes, Route, NavLink, Navigate } from "react-router-dom";
import {
  LayoutDashboard,
  MessageSquare,
  AlertTriangle,
  Wrench,
  ShieldCheck,
  Brain,
  Factory,
} from "lucide-react";
import { cn } from "@/lib/utils";
import DashboardPage from "@/pages/DashboardPage";
import ChatPage from "@/pages/ChatPage";
import AlertsPage from "@/pages/AlertsPage";
import MaintenancePage from "@/pages/MaintenancePage";
import ApprovalsPage from "@/pages/ApprovalsPage";
import MemoryPage from "@/pages/MemoryPage";

const NAV_ITEMS = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/chat", label: "Agent Chat", icon: MessageSquare },
  { to: "/alerts", label: "Alerts", icon: AlertTriangle },
  { to: "/maintenance", label: "Maintenance", icon: Wrench },
  { to: "/memory", label: "Memory", icon: Brain },
  { to: "/approvals", label: "Approvals", icon: ShieldCheck },
];

export default function App() {
  return (
    <div className="flex h-screen">
      {/* Sidebar */}
      <aside className="w-60 shrink-0 bg-white border-r border-slate-200 flex flex-col">
        <div className="p-4 border-b border-slate-200">
          <div className="flex items-center gap-2">
            <Factory className="h-6 w-6 text-blue-600" />
            <div>
              <h1 className="text-sm font-semibold text-slate-900">Smart Factory</h1>
              <p className="text-xs text-slate-500">Agent Harness Demo</p>
            </div>
          </div>
        </div>

        <nav className="flex-1 p-2 space-y-0.5">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm font-medium transition-colors",
                  isActive
                    ? "bg-blue-50 text-blue-700"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                )
              }
            >
              <Icon className="h-4 w-4" />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="p-3 border-t border-slate-200 text-xs text-slate-400">
          Harness Engineering v1.0
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 overflow-auto bg-slate-50">
        <Routes>
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/chat" element={<ChatPage />} />
          <Route path="/alerts" element={<AlertsPage />} />
          <Route path="/maintenance" element={<MaintenancePage />} />
          <Route path="/memory" element={<MemoryPage />} />
          <Route path="/approvals" element={<ApprovalsPage />} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </main>
    </div>
  );
}
