import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Award, BrainCircuit, CheckCircle2, Play, Sparkles } from "lucide-react";
import {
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
import { DataOriginBadge } from "@/components/DataProvenanceBadge";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
  Select,
} from "@/components/ui/primitives";

interface ModelVersion {
  id: number;
  model_name: string;
  model_type: string;
  version_tag: string;
  training_rows: number;
  mae: number;
  rmse: number;
  mape: number;
  r2_score: number;
  is_best: boolean;
  trained_at: string;
}

interface ForecastRow {
  id: number;
  target_date: string;
  meal_slot: string;
  menu_item_id: number;
  item_name: string;
  category: string;
  location: string;
  model_name: string;
  predicted_demand: number;
  censoring_adjusted_demand: number;
  lower_bound: number;
  upper_bound: number;
  recommended_prep_qty: number;
  effective_prep_qty: number;
  safety_stock: number;
  policy_code: string;
  data_origin: string;
  trigger_reason: string;
}

interface ForecastMeta {
  unique_trained_items: number;
  trained_item_ids: number[];
  trained_item_names: string[];
  total_training_records: number;
  active_target_date: string | null;
}

interface StockoutWarning {
  sale_id: number;
  service_date: string;
  meal_slot: string;
  item_name: string;
  units_prepared: number;
  units_sold: number;
  estimated_true_demand: number;
  estimated_lost_demand: number;
  estimated_lost_margin_inr: number;
  warning_level: string;
  message: string;
}

function ChartEmptyState() {
  return (
    <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-slate-200 bg-slate-50 text-xs font-medium text-slate-500">
      No data available for chart
    </div>
  );
}

export function ForecastingPage({ location }: { location: string }) {
  const [models, setModels] = useState<ModelVersion[]>([]);
  const [rawForecasts, setRawForecasts] = useState<ForecastRow[]>([]);
  const [meta, setMeta] = useState<ForecastMeta>({
    unique_trained_items: 0,
    trained_item_ids: [],
    trained_item_names: [],
    total_training_records: 0,
    active_target_date: null,
  });
  const [warnings, setWarnings] = useState<StockoutWarning[]>([]);
  const [targetDate, setTargetDate] = useState(() => {
    const d = new Date();
    d.setDate(d.getDate() + 1);
    return d.toISOString().slice(0, 10);
  });
  const [policyCode, setPolicyCode] = useState("BALANCED");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const activeLoc = location === "All" ? "Chennai" : location;

  const loadAll = async () => {
    try {
      const [m, f, mt, w] = await Promise.all([
        apiRequest<ModelVersion[]>("/forecast/models"),
        apiRequest<ForecastRow[]>(`/forecast/results?location=${encodeURIComponent(location)}`),
        apiRequest<ForecastMeta>(`/forecast/meta?location=${encodeURIComponent(location)}`),
        apiRequest<{ warnings: StockoutWarning[] }>(
          `/forecast/stockout-warnings?location=${encodeURIComponent(location)}`
        ),
      ]);
      setModels(m);
      setRawForecasts(f);
      setMeta(mt);
      setWarnings(w.warnings);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load forecasting data.");
    }
  };

  useEffect(() => {
    loadAll();
  }, [location]);

  // Validation rule enforcement: strictly deduplicated & strictly restricted to trained item IDs
  const forecasts = useMemo(() => {
    const trainedSet = new Set(meta.trained_item_ids);
    const seen = new Set<number>();
    const clean: ForecastRow[] = [];
    for (const row of rawForecasts) {
      if (trainedSet.size > 0 && !trainedSet.has(row.menu_item_id)) continue;
      if (seen.has(row.menu_item_id)) continue;
      seen.add(row.menu_item_id);
      clean.push(row);
    }
    return clean;
  }, [rawForecasts, meta.trained_item_ids]);

  const handleTrain = async () => {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const res = await apiRequest<{
        best_model_name: string;
        version_tag: string;
        training_rows: number;
        unique_trained_items: number;
      }>("/forecast/train", {
        method: "POST",
        body: JSON.stringify({ location }),
      });
      await apiRequest("/forecast/generate", {
        method: "POST",
        body: JSON.stringify({
          target_date: targetDate,
          location: activeLoc,
          policy_code: policyCode,
        }),
      });
      setMessage(
        `Trained 4 models on ${res.training_rows} records (${res.unique_trained_items} unique trained items). Best Model: ${res.best_model_name}.`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Training failed");
    } finally {
      setBusy(false);
    }
  };

  const handleGenerate = async () => {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const res = await apiRequest<{ count: number; target_date: string }>(
        "/forecast/generate",
        {
          method: "POST",
          body: JSON.stringify({
            target_date: targetDate,
            location: activeLoc,
            policy_code: policyCode,
          }),
        }
      );
      setMessage(
        `Generated ${res.count} forecasts for ${res.target_date} (${activeLoc} • ${policyCode}).`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Forecast generation failed");
    } finally {
      setBusy(false);
    }
  };

  const latestVersion = models[0]?.version_tag;
  const latestComparison = useMemo(() => {
    if (meta.total_training_records === 0) return [];
    const list = latestVersion
      ? models.filter((m) => m.version_tag === latestVersion)
      : models.slice(0, 4);
    return list.map((m) => ({
      ...m,
      short_name: m.model_name.replace(" Regressor", ""),
    }));
  }, [models, latestVersion, meta.total_training_records]);

  const bestModel = latestComparison.find((m) => m.is_best) || latestComparison[0] || null;
  const isConsistent =
    meta.unique_trained_items === forecasts.length &&
    forecasts.every((f) => meta.trained_item_ids.includes(f.menu_item_id));

  return (
    <div className="space-y-6">
      {/* Control Bar */}
      <Card>
        <CardContent className="flex flex-wrap items-end justify-between gap-4 pt-5">
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Target Service Date
              </label>
              <Input
                type="date"
                value={targetDate}
                onChange={(e) => setTargetDate(e.target.value)}
                className="w-44"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Cost Policy
              </label>
              <Select
                value={policyCode}
                onChange={(e) => setPolicyCode(e.target.value)}
                className="w-44"
              >
                <option value="CONSERVATIVE">Conservative</option>
                <option value="BALANCED">Balanced</option>
                <option value="AGGRESSIVE">Aggressive</option>
              </Select>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            <Button variant="outline" onClick={handleTrain} disabled={busy}>
              <BrainCircuit className="h-4 w-4" />
              Train & Compare All 4 Models
            </Button>
            <Button onClick={handleGenerate} disabled={busy}>
              <Play className="h-4 w-4" />
              Generate {activeLoc} Forecasts
            </Button>
          </div>
        </CardContent>
      </Card>

      {message && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-900">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
          {error}
        </div>
      )}

      {/* Consistency Summary Cards */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Card>
          <CardContent className="pt-4">
            <div className="text-xs text-slate-500">Unique Trained Items</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">
              {meta.unique_trained_items}
            </div>
            <div className="mt-1 truncate text-[11px] text-slate-500" title={meta.trained_item_names.join(", ")}>
              {meta.trained_item_names.length > 0
                ? meta.trained_item_names.join(", ")
                : "No uploaded items yet"}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-4">
            <div className="text-xs text-slate-500">Total Forecasted Items</div>
            <div className="mt-1 flex items-center gap-2">
              <span className="text-2xl font-bold text-emerald-700">{forecasts.length}</span>
              {meta.unique_trained_items > 0 && isConsistent && (
                <Badge variant="success">
                  <CheckCircle2 className="h-3 w-3" /> 1:1 Match
                </Badge>
              )}
            </div>
            <div className="mt-1 text-[11px] text-slate-500">
              Zero duplicates • Trained items only
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-4">
            <div className="text-xs text-slate-500">Training Records</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">
              {meta.total_training_records}
            </div>
            <div className="mt-1 text-[11px] text-slate-500">
              Active target date: {forecasts[0]?.target_date || meta.active_target_date || "—"}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-4">
            <div className="text-xs text-slate-500">Selected Best Model</div>
            <div className="mt-1 truncate text-base font-bold text-sky-700">
              {bestModel ? bestModel.model_name : "Not trained"}
            </div>
            <div className="mt-1 text-[11px] text-slate-500">
              {bestModel ? `RMSE ${bestModel.rmse.toFixed(2)} • MAE ${bestModel.mae.toFixed(2)}` : "Upload data to train"}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* 4-Model Comparison Table & Model Error Bar Chart */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>ML Model Benchmark Comparison (Holdout Split)</CardTitle>
            <CardDescription>
              Seasonal Moving Average, Exponential Smoothing, Random Forest & XGBoost evaluated on censoring-adjusted demand
            </CardDescription>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2 pr-3">Model</th>
                  <th className="py-2 pr-3">MAE</th>
                  <th className="py-2 pr-3">RMSE</th>
                  <th className="py-2 pr-3">MAPE</th>
                  <th className="py-2 pr-3">R²</th>
                  <th className="py-2">Selection</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {latestComparison.map((m) => (
                  <tr key={m.id} className={m.is_best ? "bg-emerald-50/60" : ""}>
                    <td className="py-2.5 pr-3 font-semibold text-slate-900">{m.model_name}</td>
                    <td className="py-2.5 pr-3">{m.mae.toFixed(2)}</td>
                    <td className="py-2.5 pr-3 font-medium">{m.rmse.toFixed(2)}</td>
                    <td className="py-2.5 pr-3">{m.mape.toFixed(2)}%</td>
                    <td className="py-2.5 pr-3">{m.r2_score.toFixed(3)}</td>
                    <td className="py-2.5">
                      {m.is_best ? (
                        <Badge variant="success">
                          <Award className="h-3 w-3" /> Best Model
                        </Badge>
                      ) : (
                        <span className="text-slate-400">Candidate</span>
                      )}
                    </td>
                  </tr>
                ))}
                {latestComparison.length === 0 && (
                  <tr>
                    <td colSpan={6} className="py-6 text-center text-slate-400">
                      Click "Train & Compare All 4 Models" once historical logs are imported.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Model Error Comparison (MAE vs RMSE)</CardTitle>
            <CardDescription>
              Holdout prediction error per model (lower error indicates higher accuracy)
            </CardDescription>
          </CardHeader>
          <CardContent className="h-72">
            {latestComparison.length === 0 ? (
              <ChartEmptyState />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={latestComparison}
                  margin={{ top: 10, right: 16, left: 16, bottom: 32 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis
                    dataKey="short_name"
                    interval={0}
                    angle={-15}
                    textAnchor="end"
                    height={55}
                    tick={{ fontSize: 11, fill: "#334155" }}
                    label={{ value: "Forecasting Models", position: "insideBottom", offset: -4, fontSize: 11, fill: "#475569" }}
                  />
                  <YAxis
                    tick={{ fontSize: 11, fill: "#334155" }}
                    label={{ value: "Error (Units)", angle: -90, position: "insideLeft", offset: -4, fontSize: 11, fill: "#475569" }}
                  />
                  <Tooltip />
                  <Legend verticalAlign="top" height={32} wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="mae" name="MAE (Units)" fill="#0284c7" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="rmse" name="RMSE (Units)" fill="#0f172a" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Forecast Demand vs Recommended Prep + 90% Uncertainty Bounds Charts (Unified Dataset) */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Forecast Demand vs Recommended Preparation</CardTitle>
            <CardDescription>
              Displays all {forecasts.length} trained items with predicted demand and effective preparation quantity
            </CardDescription>
          </CardHeader>
          <CardContent className="h-80">
            {forecasts.length === 0 ? (
              <ChartEmptyState />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={forecasts}
                  margin={{ top: 12, right: 16, left: 16, bottom: 42 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis
                    dataKey="item_name"
                    interval={0}
                    angle={-25}
                    textAnchor="end"
                    height={68}
                    tick={{ fontSize: 11, fill: "#334155" }}
                    label={{ value: "Menu Items", position: "insideBottom", offset: -6, fontSize: 11, fill: "#475569" }}
                  />
                  <YAxis
                    tick={{ fontSize: 11, fill: "#334155" }}
                    label={{ value: "Quantity (Units)", angle: -90, position: "insideLeft", offset: -4, fontSize: 11, fill: "#475569" }}
                  />
                  <Tooltip />
                  <Legend verticalAlign="top" height={34} wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="predicted_demand" name="Predicted Demand" fill="#0284c7" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="effective_prep_qty" name="Effective Prep Qty" fill="#047857" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Demand Uncertainty Bounds (90% Confidence Range)</CardTitle>
            <CardDescription>
              Lower bound, predicted mean, and upper bound across all {forecasts.length} trained items
            </CardDescription>
          </CardHeader>
          <CardContent className="h-80">
            {forecasts.length === 0 ? (
              <ChartEmptyState />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={forecasts}
                  margin={{ top: 12, right: 16, left: 16, bottom: 42 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis
                    dataKey="item_name"
                    interval={0}
                    angle={-25}
                    textAnchor="end"
                    height={68}
                    tick={{ fontSize: 11, fill: "#334155" }}
                    label={{ value: "Menu Items", position: "insideBottom", offset: -6, fontSize: 11, fill: "#475569" }}
                  />
                  <YAxis
                    tick={{ fontSize: 11, fill: "#334155" }}
                    label={{ value: "Demand Bounds (Units)", angle: -90, position: "insideLeft", offset: -4, fontSize: 11, fill: "#475569" }}
                  />
                  <Tooltip />
                  <Legend verticalAlign="top" height={34} wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="lower_bound" name="Lower Bound (5%)" fill="#94a3b8" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="predicted_demand" name="Predicted Mean" fill="#0284c7" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="upper_bound" name="Upper Bound (95%)" fill="#d97706" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Forecasts Table */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-emerald-700" />
            Generated Demand Forecasts & Uncertainty Bounds ({forecasts.length} Unique Trained Items)
          </CardTitle>
          <CardDescription>
            Displays genuine predictions strictly for items present in the uploaded training dataset (no duplicates, no untrained items)
          </CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="py-2 pr-3">Target Date</th>
                <th className="py-2 pr-3">Item / Slot</th>
                <th className="py-2 pr-3">Model</th>
                <th className="py-2 pr-3">Predicted Demand</th>
                <th className="py-2 pr-3">90% Confidence Range</th>
                <th className="py-2 pr-3">Rec Prep (+Safety)</th>
                <th className="py-2 pr-3">Trigger</th>
                <th className="py-2">Origin</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {forecasts.map((f) => (
                <tr key={f.menu_item_id}>
                  <td className="py-2.5 pr-3 font-medium">{f.target_date}</td>
                  <td className="py-2.5 pr-3">
                    <div className="font-semibold text-slate-900">{f.item_name}</div>
                    <div className="text-slate-500">{f.meal_slot} • {f.location}</div>
                  </td>
                  <td className="py-2.5 pr-3 text-slate-600">{f.model_name}</td>
                  <td className="py-2.5 pr-3 font-semibold text-sky-700">{f.predicted_demand.toFixed(1)}</td>
                  <td className="py-2.5 pr-3 font-mono text-slate-600">
                    [{f.lower_bound.toFixed(0)} – {f.upper_bound.toFixed(0)}]
                  </td>
                  <td className="py-2.5 pr-3 font-semibold text-emerald-700">
                    {f.effective_prep_qty} <span className="text-[11px] font-normal text-slate-500">(+{f.safety_stock})</span>
                  </td>
                  <td className="py-2.5 pr-3">
                    <Badge variant="outline">{f.trigger_reason}</Badge>
                  </td>
                  <td className="py-2.5">
                    <DataOriginBadge origin={f.data_origin} />
                  </td>
                </tr>
              ))}
              {forecasts.length === 0 && (
                <tr>
                  <td colSpan={8} className="py-6 text-center text-slate-400">
                    No forecasts generated yet. Upload training logs and click "Train & Compare All 4 Models".
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>

      {/* Module 5: Stock-Out Censoring Panel */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-amber-600" />
            Module 5: Stock-Out Censoring & Hidden Demand Estimation (AT-01)
          </CardTitle>
          <CardDescription>
            When Prepared = Sold (e.g. 100 = 100), truncated-normal estimation recovers unconstrained demand instead of capping forecasts at 100
          </CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="py-2 pr-3">Date</th>
                <th className="py-2 pr-3">Item / Slot</th>
                <th className="py-2 pr-3">Prepared</th>
                <th className="py-2 pr-3">Observed Sold</th>
                <th className="py-2 pr-3">Est. True Demand</th>
                <th className="py-2 pr-3">Hidden Lost Demand</th>
                <th className="py-2">Est. Lost Margin</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {warnings.map((w) => (
                <tr key={w.sale_id}>
                  <td className="py-2.5 pr-3 font-medium">{w.service_date}</td>
                  <td className="py-2.5 pr-3 font-semibold text-slate-900">
                    {w.item_name} <span className="font-normal text-slate-500">({w.meal_slot})</span>
                  </td>
                  <td className="py-2.5 pr-3">{w.units_prepared}</td>
                  <td className="py-2.5 pr-3">{w.units_sold}</td>
                  <td className="py-2.5 pr-3 font-semibold text-amber-700">{w.estimated_true_demand.toFixed(1)}</td>
                  <td className="py-2.5 pr-3">
                    <Badge variant="warning">+{w.estimated_lost_demand.toFixed(1)} units</Badge>
                  </td>
                  <td className="py-2.5 font-medium text-rose-700">₹{w.estimated_lost_margin_inr.toFixed(2)}</td>
                </tr>
              ))}
              {warnings.length === 0 && (
                <tr>
                  <td colSpan={7} className="py-6 text-center text-slate-400">
                    No censored stock-out days detected in the current dataset.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
