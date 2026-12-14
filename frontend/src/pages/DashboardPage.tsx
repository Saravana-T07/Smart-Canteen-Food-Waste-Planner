import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  AlertTriangle,
  CheckCircle2,
  IndianRupee,
  RefreshCw,
  ShoppingBag,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiRequest } from "@/lib/api";
import { formatINR, formatNum } from "@/lib/utils";
import { DataOriginBadge, ProvenanceBanner } from "@/components/DataProvenanceBadge";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/primitives";
import type { NavTab } from "@/components/Layout";

interface DashboardResponse {
  kpis: {
    total_records: number;
    total_units_prepared: number;
    total_units_sold: number;
    total_leftover_units: number;
    total_revenue_inr: number;
    total_waste_cost_inr: number;
    estimated_net_profit_inr: number;
    waste_percentage: number;
    data_quality_score: number;
    censored_stockout_count: number;
    manager_overrides_count: number;
    forecast_accuracy_pct: number | null;
  };
  best_model: {
    model_name: string;
    version_tag: string;
    mae: number;
    rmse: number;
    mape: number;
    r2_score: number;
  } | null;
  demand_trends: Array<{
    date: string;
    prepared: number;
    sold: number;
    leftover: number;
    estimated_true_demand: number;
    revenue_inr: number;
    waste_cost_inr: number;
  }>;
  forecast_trends: Array<{
    date: string;
    predicted_demand: number;
    recommended_prep_qty: number;
    effective_prep_qty: number;
    data_origin: string;
  }>;
  top_selling_items: Array<{
    item_name: string;
    units_sold: number;
    waste_pct: number;
    revenue_inr: number;
    censored_days: number;
  }>;
  low_performing_items: Array<{
    item_name: string;
    units_sold: number;
    leftover_units: number;
    waste_pct: number;
  }>;
  stockout_warnings: Array<{
    sale_id: number;
    service_date: string;
    item_name: string;
    units_prepared: number;
    units_sold: number;
    estimated_true_demand: number;
    estimated_lost_demand: number;
    message: string;
  }>;
  provenance: {
    sources: Array<{
      source_type: string;
      source_name: string;
      location: string;
      last_collected_at: string;
    }>;
    date_range_start: string | null;
    date_range_end: string | null;
  };
}

export function DashboardPage({
  location,
  onNavigate,
}: {
  location: string;
  onNavigate: (tab: NavTab) => void;
}) {
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await apiRequest<DashboardResponse>(
        `/analytics/dashboard?location=${encodeURIComponent(location)}`
      );
      setData(res);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load dashboard analytics.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [location]);

  const handleLoadBenchmarkAndTrain = async () => {
    setBusyAction(true);
    setErrorMsg(null);
    try {
      await apiRequest("/data/import-benchmark", { method: "POST" });
      await apiRequest("/forecast/train", {
        method: "POST",
        body: JSON.stringify({ location: "Chennai" }),
      });
      await apiRequest("/forecast/generate", {
        method: "POST",
        body: JSON.stringify({ location: "Chennai", policy_code: "BALANCED" }),
      });
      await load();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to import benchmark or train models.");
    } finally {
      setBusyAction(false);
    }
  };

  if (loading && !data) {
    return <div className="py-16 text-center text-sm text-slate-500">Loading analytics dashboard...</div>;
  }

  const kpis = data?.kpis;

  return (
    <div className="space-y-6">
      {errorMsg && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
          {errorMsg}
        </div>
      )}
      <ProvenanceBanner
        sources={data?.provenance.sources || []}
        dateStart={data?.provenance.date_range_start || null}
        dateEnd={data?.provenance.date_range_end || null}
      />

      {kpis && kpis.total_records === 0 && (
        <Card className="border-amber-200 bg-amber-50/60">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-amber-900">
              <Upload className="h-5 w-5" />
              No Canteen Sales Logs Loaded Yet
            </CardTitle>
            <CardDescription className="text-amber-800">
              This system avoids fake/random datasets. Upload your real Indian canteen CSV log, enter daily logs manually, or import the documented 42-day Chennai Campus Canteen Reference Log to evaluate the ML pipeline.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-3">
            <Button onClick={() => onNavigate("data")}>
              Go to Data Collection & CSV Upload
            </Button>
            <Button
              variant="outline"
              onClick={handleLoadBenchmarkAndTrain}
              disabled={busyAction}
            >
              <Sparkles className="h-4 w-4" />
              {busyAction
                ? "Importing Reference Log & Training Models..."
                : "Import 42-Day Chennai Reference Log & Run ML"}
            </Button>
          </CardContent>
        </Card>
      )}

      {/* KPI Row */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
          <Card>
            <CardContent className="pt-5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-500">Total Revenue (Actual)</span>
                <IndianRupee className="h-4 w-4 text-emerald-600" />
              </div>
              <div className="mt-2 text-2xl font-bold text-slate-900">
                {formatINR(kpis?.total_revenue_inr)}
              </div>
              <div className="mt-1 text-xs text-slate-500">
                Est. Net Profit: <span className="font-semibold text-emerald-700">{formatINR(kpis?.estimated_net_profit_inr)}</span>
              </div>
            </CardContent>
          </Card>
        </motion.div>

        <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.05 }}>
          <Card>
            <CardContent className="pt-5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-500">Units Sold / Prepared</span>
                <ShoppingBag className="h-4 w-4 text-sky-600" />
              </div>
              <div className="mt-2 text-2xl font-bold text-slate-900">
                {formatNum(kpis?.total_units_sold)} <span className="text-sm font-normal text-slate-400">/ {formatNum(kpis?.total_units_prepared)}</span>
              </div>
              <div className="mt-1 text-xs text-slate-500">
                {formatNum(kpis?.total_records)} reconciled service logs
              </div>
            </CardContent>
          </Card>
        </motion.div>

        <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 }}>
          <Card>
            <CardContent className="pt-5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-500">Waste Rate & Leftover Cost</span>
                <Trash2 className="h-4 w-4 text-amber-600" />
              </div>
              <div className="mt-2 text-2xl font-bold text-slate-900">
                {kpis?.waste_percentage ?? 0}%
              </div>
              <div className="mt-1 text-xs text-slate-500">
                {formatNum(kpis?.total_leftover_units)} units • <span className="font-semibold text-rose-600">{formatINR(kpis?.total_waste_cost_inr)}</span>
              </div>
            </CardContent>
          </Card>
        </motion.div>

        <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.15 }}>
          <Card>
            <CardContent className="pt-5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-500">Data Quality & ML Accuracy</span>
                <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              </div>
              <div className="mt-2 flex items-baseline gap-2">
                <span className="text-2xl font-bold text-slate-900">{kpis?.data_quality_score ?? 100}%</span>
                {kpis?.forecast_accuracy_pct !== null && kpis?.forecast_accuracy_pct !== undefined && (
                  <Badge variant="info">{kpis.forecast_accuracy_pct}% ML Acc</Badge>
                )}
              </div>
              <div className="mt-1 text-xs text-slate-500">
                Stock-out censored days: <span className="font-semibold text-amber-700">{kpis?.censored_stockout_count ?? 0}</span> • Overrides: {kpis?.manager_overrides_count ?? 0}
              </div>
            </CardContent>
          </Card>
        </motion.div>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Demand vs Prepared vs Censoring-Adjusted True Demand</CardTitle>
              <CardDescription>
                Daily aggregate units across historical records (shows hidden demand above observed sales)
              </CardDescription>
            </div>
            <DataOriginBadge origin="historical" />
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data?.demand_trends || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Area type="monotone" dataKey="prepared" name="Prepared" stroke="#64748b" fill="#cbd5e1" fillOpacity={0.3} />
                <Area type="monotone" dataKey="sold" name="Observed Sold" stroke="#047857" fill="#10b981" fillOpacity={0.25} />
                <Area type="monotone" dataKey="estimated_true_demand" name="Est. True Demand" stroke="#d97706" fill="#f59e0b" fillOpacity={0.15} />
              </AreaChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Leftover Units & Waste Cost Trend</CardTitle>
              <CardDescription>
                Daily leftover quantity (units) and disposal/spoilage cost (INR)
              </CardDescription>
            </div>
            <Button size="sm" variant="outline" onClick={load}>
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </Button>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.demand_trends || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="leftover" name="Leftover Units" fill="#f59e0b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      {/* Top Selling / Low Performing / Stock-out Warnings */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Top Selling Menu Items</CardTitle>
            <CardDescription>Highest demand & revenue contribution</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {(data?.top_selling_items || []).map((item) => (
              <div key={item.item_name} className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 text-xs">
                <div>
                  <div className="font-semibold text-slate-900">{item.item_name}</div>
                  <div className="text-slate-500">
                    {formatNum(item.units_sold)} sold • Waste {item.waste_pct}%
                  </div>
                </div>
                <div className="text-right">
                  <div className="font-semibold text-emerald-700">{formatINR(item.revenue_inr)}</div>
                  {item.censored_days > 0 && (
                    <span className="text-[11px] font-medium text-amber-700">
                      {item.censored_days} stock-out days
                    </span>
                  )}
                </div>
              </div>
            ))}
            {(!data?.top_selling_items || data.top_selling_items.length === 0) && (
              <p className="text-xs text-slate-400">No items logged yet.</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>High-Waste / Low Performing Items</CardTitle>
            <CardDescription>Items requiring prep tightening or policy shift</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {(data?.low_performing_items || []).map((item) => (
              <div key={item.item_name} className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 text-xs">
                <div>
                  <div className="font-semibold text-slate-900">{item.item_name}</div>
                  <div className="text-slate-500">{formatNum(item.leftover_units)} leftover units</div>
                </div>
                <Badge variant={item.waste_pct > 12 ? "danger" : "warning"}>
                  {item.waste_pct}% Waste
                </Badge>
              </div>
            ))}
            {(!data?.low_performing_items || data.low_performing_items.length === 0) && (
              <p className="text-xs text-slate-400">No items logged yet.</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-amber-600" />
              Stock-Out Censoring Alerts
            </CardTitle>
            <CardDescription>Days where prepared = sold masked true demand</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {(data?.stockout_warnings || []).slice(0, 5).map((w) => (
              <div key={w.sale_id} className="rounded-lg border border-amber-200 bg-amber-50/70 p-2.5 text-xs">
                <div className="flex items-center justify-between font-semibold text-amber-900">
                  <span>{w.item_name} ({w.service_date})</span>
                  <span>+{w.estimated_lost_demand.toFixed(1)} hidden</span>
                </div>
                <div className="mt-1 text-amber-800">
                  Prep {w.units_prepared} = Sold {w.units_sold} → Est. True Demand {w.estimated_true_demand.toFixed(1)}
                </div>
              </div>
            ))}
            {(!data?.stockout_warnings || data.stockout_warnings.length === 0) && (
              <p className="text-xs text-slate-400">No stock-out censoring detected.</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
