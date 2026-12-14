import { useEffect, useState } from "react";
import { Edit3, ShieldAlert, Sliders } from "lucide-react";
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
import { formatINR } from "@/lib/utils";
import { DataOriginBadge } from "@/components/DataProvenanceBadge";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Select } from "@/components/ui/primitives";

interface MenuItem {
  id: number;
  name: string;
  default_meal_slot: string;
  unit_cost_inr: number;
  selling_price_inr: number;
  shortage_penalty_inr: number;
  waste_penalty_inr: number;
  shelf_life_hours: number;
}

interface PolicyEval {
  policy_code: string;
  policy_name: string;
  recommended_prep_qty: number;
  safety_stock: number;
  shelf_life_cap_qty: number;
  shelf_life_hours: number;
  effective_service_level: number;
  production_cost_inr: number;
  expected_waste_units: number;
  expected_waste_cost_inr: number;
  expected_lost_sale_cost_inr: number;
  expected_revenue_inr: number;
  expected_net_profit_inr: number;
}

interface SimulationResult {
  menu_item_id: number;
  item_name: string;
  predicted_demand: number;
  policies: PolicyEval[];
  optimal_profit_policy: string;
}

interface ForecastRow {
  id: number;
  target_date: string;
  meal_slot: string;
  menu_item_id: number;
  item_name: string;
  predicted_demand: number;
  lower_bound: number;
  upper_bound: number;
  recommended_prep_qty: number;
  effective_prep_qty: number;
  safety_stock: number;
  policy_code: string;
  expected_waste_cost_inr: number;
  expected_net_profit_inr: number;
  data_origin: string;
}

interface OverrideRecord {
  id: number;
  target_date: string;
  meal_slot: string;
  item_name: string;
  override_type: string;
  previous_value: number;
  new_value: number;
  reason: string;
  manager_email: string;
  created_at: string;
}

export function OptimizationPage({ location }: { location: string }) {
  const [menuItems, setMenuItems] = useState<MenuItem[]>([]);
  const [forecasts, setForecasts] = useState<ForecastRow[]>([]);
  const [overrides, setOverrides] = useState<OverrideRecord[]>([]);
  const [selectedItemId, setSelectedItemId] = useState<number>(1);
  const [shortagePenalty, setShortagePenalty] = useState<string>("25");
  const [wastePenalty, setWastePenalty] = useState<string>("8");
  const [sim, setSim] = useState<SimulationResult | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Override form state
  const [overrideTarget, setOverrideTarget] = useState<ForecastRow | null>(null);
  const [overrideType, setOverrideType] = useState<"preparation_qty" | "forecast">("preparation_qty");
  const [overrideVal, setOverrideVal] = useState<string>("");
  const [overrideReason, setOverrideReason] = useState<string>("");

  const loadData = async () => {
    setErrorMsg(null);
    try {
      const [items, fcs, ovs] = await Promise.all([
        apiRequest<MenuItem[]>("/menu"),
        apiRequest<ForecastRow[]>(`/forecast/results?location=${encodeURIComponent(location)}`),
        apiRequest<OverrideRecord[]>("/overrides"),
      ]);
      setMenuItems(items);
      setForecasts(fcs);
      setOverrides(ovs);
      if (items.length > 0) {
        const current = items.find((m) => m.id === selectedItemId) || items[0];
        setSelectedItemId(current.id);
        setShortagePenalty(String(current.shortage_penalty_inr));
        setWastePenalty(String(current.waste_penalty_inr));
        await runSimulation(current.id, current.shortage_penalty_inr, current.waste_penalty_inr, false);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load optimization data.");
    }
  };

  useEffect(() => {
    loadData();
  }, [location]);

  const runSimulation = async (
    itemId: number,
    sPenalty: number,
    wPenalty: number,
    persist = false
  ) => {
    setErrorMsg(null);
    try {
      const res = await apiRequest<SimulationResult>("/optimization/simulate", {
        method: "POST",
        body: JSON.stringify({
          menu_item_id: itemId,
          custom_shortage_penalty: sPenalty,
          custom_waste_penalty: wPenalty,
          persist_shortage_penalty: persist,
        }),
      });
      setSim(res);
      if (persist) {
        setStatusMsg(
          `Updated shortage penalty to ₹${sPenalty} for ${res.item_name} and recalculated preparation recommendations (AT-03).`
        );
        const fcs = await apiRequest<ForecastRow[]>(`/forecast/results?location=${encodeURIComponent(location)}`);
        setForecasts(fcs);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to simulate cost policy.");
    }
  };

  const handleApplyOverride = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!overrideTarget) return;
    setErrorMsg(null);
    try {
      await apiRequest("/overrides", {
        method: "POST",
        body: JSON.stringify({
          forecast_result_id: overrideTarget.id,
          override_type: overrideType,
          new_value: Number(overrideVal),
          reason: overrideReason,
        }),
      });
      setStatusMsg(
        `Manager override saved for ${overrideTarget.item_name} (${overrideTarget.target_date}) with full audit trail.`
      );
      setOverrideTarget(null);
      setOverrideReason("");
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to apply override.");
    }
  };

  return (
    <div className="space-y-6">
      {statusMsg && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-900">
          {statusMsg}
        </div>
      )}
      {errorMsg && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
          {errorMsg}
        </div>
      )}

      {/* Module 7: Cost Optimization Simulator (AT-03) */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Sliders className="h-4 w-4 text-emerald-700" />
            Module 7: Cost Optimization Simulator (Waste vs Lost-Sales Trade-off — AT-03)
          </CardTitle>
          <CardDescription>
            Compare Conservative, Balanced, and Aggressive policies under configurable shortage & waste penalties with NFR-01 shelf-life guardrails
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Menu Item</label>
              <Select
                value={selectedItemId}
                onChange={(e) => {
                  const id = Number(e.target.value);
                  setSelectedItemId(id);
                  const found = menuItems.find((m) => m.id === id);
                  if (found) {
                    setShortagePenalty(String(found.shortage_penalty_inr));
                    setWastePenalty(String(found.waste_penalty_inr));
                    runSimulation(id, found.shortage_penalty_inr, found.waste_penalty_inr, false);
                  }
                }}
              >
                {menuItems.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name} ({m.default_meal_slot})
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Shortage Penalty (₹ / unit)
              </label>
              <Input
                type="number"
                min="0"
                step="1"
                value={shortagePenalty}
                onChange={(e) => {
                  setShortagePenalty(e.target.value);
                  runSimulation(selectedItemId, Number(e.target.value || 0), Number(wastePenalty || 0), false);
                }}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Waste Disposal Penalty (₹ / unit)
              </label>
              <Input
                type="number"
                min="0"
                step="1"
                value={wastePenalty}
                onChange={(e) => {
                  setWastePenalty(e.target.value);
                  runSimulation(selectedItemId, Number(shortagePenalty || 0), Number(e.target.value || 0), false);
                }}
              />
            </div>
            <div className="flex items-end">
              <Button
                className="w-full"
                onClick={() =>
                  runSimulation(selectedItemId, Number(shortagePenalty || 0), Number(wastePenalty || 0), true)
                }
              >
                Apply Penalty & Recalculate
              </Button>
            </div>
          </div>

          {sim && (
            <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                {sim.policies.map((p) => (
                  <div
                    key={p.policy_code}
                    className={`rounded-xl border p-4 text-xs ${
                      p.policy_code === sim.optimal_profit_policy
                        ? "border-emerald-500 bg-emerald-50/50"
                        : "border-slate-200 bg-slate-50/60"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-slate-900">{p.policy_code}</span>
                      {p.policy_code === sim.optimal_profit_policy && (
                        <Badge variant="success">Best Profit</Badge>
                      )}
                    </div>
                    <div className="mt-2 text-2xl font-bold text-emerald-700">
                      {p.recommended_prep_qty} <span className="text-xs font-normal text-slate-500">units</span>
                    </div>
                    <div className="mt-1 text-slate-600">
                      Safety Stock: +{p.safety_stock} • SL: {(p.effective_service_level * 100).toFixed(0)}%
                    </div>
                    <div className="mt-2 space-y-1 border-t border-slate-200 pt-2">
                      <div>Prod Cost: {formatINR(p.production_cost_inr)}</div>
                      <div>Waste Cost: {formatINR(p.expected_waste_cost_inr)}</div>
                      <div>Lost-Sale Cost: {formatINR(p.expected_lost_sale_cost_inr)}</div>
                      <div className="font-semibold text-slate-900">
                        Net Profit: {formatINR(p.expected_net_profit_inr)}
                      </div>
                    </div>
                    <div className="mt-2 flex items-center gap-1 text-[11px] text-slate-500">
                      <ShieldAlert className="h-3 w-3 text-amber-600" />
                      Shelf-life cap: {p.shelf_life_cap_qty} ({p.shelf_life_hours}h)
                    </div>
                  </div>
                ))}
              </div>

              <div className="h-64 rounded-xl border border-slate-200 p-3">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={sim.policies}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="policy_code" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="expected_waste_cost_inr" name="Waste Cost (₹)" fill="#f59e0b" />
                    <Bar dataKey="expected_lost_sale_cost_inr" name="Lost Sale Cost (₹)" fill="#e11d48" />
                    <Bar dataKey="expected_net_profit_inr" name="Expected Net Profit (₹)" fill="#047857" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Module 6 & 10: Smart Preparation Recommendations + Manager Override */}
      <Card>
        <CardHeader>
          <CardTitle>Module 6 & 10: Smart Preparation Plan & Manager Overrides</CardTitle>
          <CardDescription>
            Review ML preparation quantities, expected waste & net profit, or override with mandatory justification
          </CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="py-2 pr-3">Date</th>
                <th className="py-2 pr-3">Item / Slot</th>
                <th className="py-2 pr-3">Forecast (90% CI)</th>
                <th className="py-2 pr-3">Effective Prep</th>
                <th className="py-2 pr-3">Exp. Waste Cost</th>
                <th className="py-2 pr-3">Exp. Net Profit</th>
                <th className="py-2 pr-3">Origin</th>
                <th className="py-2 text-right">Override</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {forecasts.slice(0, 20).map((f) => (
                <tr key={f.id}>
                  <td className="py-2.5 pr-3 font-medium">{f.target_date}</td>
                  <td className="py-2.5 pr-3">
                    <div className="font-semibold text-slate-900">{f.item_name}</div>
                    <div className="text-slate-500">{f.meal_slot} • {f.policy_code}</div>
                  </td>
                  <td className="py-2.5 pr-3">
                    {f.predicted_demand.toFixed(1)} [{f.lower_bound.toFixed(0)}–{f.upper_bound.toFixed(0)}]
                  </td>
                  <td className="py-2.5 pr-3 font-bold text-emerald-700">{f.effective_prep_qty}</td>
                  <td className="py-2.5 pr-3 text-amber-700">{formatINR(f.expected_waste_cost_inr)}</td>
                  <td className="py-2.5 pr-3 font-semibold text-slate-900">{formatINR(f.expected_net_profit_inr)}</td>
                  <td className="py-2.5 pr-3"><DataOriginBadge origin={f.data_origin} /></td>
                  <td className="py-2.5 text-right">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => {
                        setOverrideTarget(f);
                        setOverrideType("preparation_qty");
                        setOverrideVal(String(f.effective_prep_qty));
                      }}
                    >
                      <Edit3 className="h-3.5 w-3.5" />
                      Override
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      {overrideTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <Card className="w-full max-w-md">
            <CardHeader>
              <CardTitle>Apply Manager Override — {overrideTarget.item_name}</CardTitle>
              <CardDescription>
                Target Date: {overrideTarget.target_date} ({overrideTarget.meal_slot}) • Logged to immutable audit trail
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleApplyOverride} className="space-y-3">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Override Field</label>
                  <Select
                    value={overrideType}
                    onChange={(e) => setOverrideType(e.target.value as "preparation_qty" | "forecast")}
                  >
                    <option value="preparation_qty">Preparation Quantity</option>
                    <option value="forecast">Demand Forecast</option>
                  </Select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">New Value (Units)</label>
                  <Input
                    type="number"
                    min="0"
                    value={overrideVal}
                    onChange={(e) => setOverrideVal(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Reason (Mandatory)</label>
                  <Input
                    value={overrideReason}
                    onChange={(e) => setOverrideReason(e.target.value)}
                    placeholder="e.g. Campus sports guests / Unexpected hostel closure"
                    required
                  />
                </div>
                <div className="flex justify-end gap-2 pt-2">
                  <Button type="button" variant="outline" onClick={() => setOverrideTarget(null)}>
                    Cancel
                  </Button>
                  <Button type="submit">Save Override</Button>
                </div>
              </form>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Override Audit Trail */}
      <Card>
        <CardHeader>
          <CardTitle>Manager Override History</CardTitle>
          <CardDescription>Full traceability of previous vs overridden values and manager justification</CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="py-2 pr-3">Timestamp</th>
                <th className="py-2 pr-3">Item / Date</th>
                <th className="py-2 pr-3">Field</th>
                <th className="py-2 pr-3">Prev → New</th>
                <th className="py-2 pr-3">Reason</th>
                <th className="py-2">Manager</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {overrides.map((o) => (
                <tr key={o.id}>
                  <td className="py-2 pr-3 text-slate-500">{new Date(o.created_at).toLocaleString("en-IN")}</td>
                  <td className="py-2 pr-3 font-medium">{o.item_name} ({o.target_date})</td>
                  <td className="py-2 pr-3">{o.override_type}</td>
                  <td className="py-2 pr-3 font-mono">
                    {o.previous_value} → <span className="font-bold text-amber-700">{o.new_value}</span>
                  </td>
                  <td className="py-2 pr-3">{o.reason}</td>
                  <td className="py-2 text-slate-600">{o.manager_email}</td>
                </tr>
              ))}
              {overrides.length === 0 && (
                <tr>
                  <td colSpan={6} className="py-5 text-center text-slate-400">
                    No manager overrides recorded yet.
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
