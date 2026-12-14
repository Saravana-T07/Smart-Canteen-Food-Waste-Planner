import React, { useState } from "react";
import {
  BarChart3,
  CalendarDays,
  Database,
  FileSpreadsheet,
  LogOut,
  Menu,
  Scale,
  TrendingUp,
  Utensils,
  X,
} from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { Badge, Select } from "@/components/ui/primitives";

export type NavTab =
  | "dashboard"
  | "data"
  | "forecast"
  | "optimization"
  | "events"
  | "reports";

const LOCATIONS = [
  "All",
  "Chennai",
  "Bengaluru",
  "Hyderabad",
  "Mumbai",
  "Delhi",
  "Coimbatore",
  "Salem",
];

const NAV_ITEMS: Array<{ id: NavTab; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: "dashboard", label: "Analytics Dashboard", icon: BarChart3 },
  { id: "data", label: "Data Collection & Audit", icon: Database },
  { id: "forecast", label: "ML Forecasting & Censoring", icon: TrendingUp },
  { id: "optimization", label: "Cost Optimizer & Overrides", icon: Scale },
  { id: "events", label: "Events & Weather", icon: CalendarDays },
  { id: "reports", label: "Reports & Admin", icon: FileSpreadsheet },
];

export function Layout({
  activeTab,
  onTabChange,
  location,
  onLocationChange,
  children,
}: {
  activeTab: NavTab;
  onTabChange: (t: NavTab) => void;
  location: string;
  onLocationChange: (loc: string) => void;
  children: React.ReactNode;
}) {
  const { user, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-slate-900 text-slate-100">
      <div>
        <div className="flex items-center gap-3 border-b border-slate-800 px-5 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-600 text-white">
            <Utensils className="h-5 w-5" />
          </div>
          <div>
            <div className="text-sm font-bold leading-tight text-white">Smart Canteen</div>
            <div className="text-[11px] text-emerald-300">Food Waste Planner</div>
          </div>
        </div>

        <nav className="space-y-1 px-3 py-4">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => {
                  onTabChange(item.id);
                  setMobileOpen(false);
                }}
                className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm font-medium transition-colors ${
                  active
                    ? "bg-emerald-600 text-white"
                    : "text-slate-300 hover:bg-slate-800 hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      <div className="border-t border-slate-800 p-4">
        <div className="mb-3 rounded-lg bg-slate-800/80 p-3 text-xs">
          <div className="font-semibold text-white">{user?.full_name}</div>
          <div className="truncate text-slate-400">{user?.email}</div>
          <div className="mt-1.5 flex items-center gap-2">
            <Badge variant="success" className="border-emerald-700 bg-emerald-950 text-emerald-300">
              {user?.role?.toUpperCase()}
            </Badge>
            <span className="text-[11px] text-slate-400">{user?.location}</span>
          </div>
        </div>
        <button
          onClick={logout}
          className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-700 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800 hover:text-white"
        >
          <LogOut className="h-3.5 w-3.5" />
          Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-slate-50">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 lg:block">{sidebarContent}</aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-64">{sidebarContent}</div>
          <div
            className="flex-1 bg-black/50"
            onClick={() => setMobileOpen(false)}
          />
        </div>
      )}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center justify-between border-b border-slate-200 bg-white/95 px-4 py-3 backdrop-blur lg:px-6">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(!mobileOpen)}
              className="rounded-lg border border-slate-200 p-1.5 text-slate-600 lg:hidden"
              aria-label="Toggle Menu"
            >
              {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
            <div>
              <h1 className="text-base font-bold text-slate-900 sm:text-lg">
                {NAV_ITEMS.find((n) => n.id === activeTab)?.label}
              </h1>
              <p className="hidden text-xs text-slate-500 sm:block">
                SRS ML-05 • Demand Forecasting, Stock-Out Censoring & Decision Analytics
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2">
              <span className="hidden text-xs font-medium text-slate-500 sm:inline">
                Canteen Hub:
              </span>
              <Select
                value={location}
                onChange={(e) => onLocationChange(e.target.value)}
                className="h-8 w-36 text-xs"
              >
                {LOCATIONS.map((loc) => (
                  <option key={loc} value={loc}>
                    {loc === "All" ? "All Indian Hubs" : loc}
                  </option>
                ))}
              </Select>
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6">{children}</main>
      </div>
    </div>
  );
}
