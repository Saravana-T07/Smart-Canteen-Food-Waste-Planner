import React, { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, Download, Plus, Sparkles, Trash2, Upload } from "lucide-react";
import { apiDownload, apiRequest } from "@/lib/api";
import { DataOriginBadge } from "@/components/DataProvenanceBadge";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Select } from "@/components/ui/primitives";

interface MenuItem {
  id: number;
  item_code: string;
  name: string;
  category: string;
  default_meal_slot: string;
  price_band: string;
}

interface DailySaleRow {
  id: number;
  service_date: string;
  meal_slot: string;
  menu_item_id: number;
  item_name: string;
  location: string;
  source_type: string;
  source_name: string;
  units_prepared: number;
  units_sold: number;
  leftover_units: number;
  price_band: string;
  event_flag: string;
  day_type: string;
  weather_condition: string;
  temperature_c: number | null;
  rainfall_mm: number | null;
  is_reconciled: boolean;
  validation_status: string;
  validation_notes: string;
  is_stockout_censored: boolean;
  estimated_true_demand: number;
  data_origin: string;
  collected_at: string;
}

interface DataQuality {
  total_records: number;
  valid_records: number;
  invalid_records: number;
  missing_data_records: number;
  closure_records: number;
  censored_stockout_records: number;
  data_quality_score: number;
  issues: Array<{
    id: number;
    service_date: string;
    meal_slot: string;
    units_prepared: number;
    units_sold: number;
    leftover_units: number;
    validation_status: string;
    validation_notes: string;
  }>;
}

export function DataCollectionPage({ location }: { location: string }) {
  const [menuItems, setMenuItems] = useState<MenuItem[]>([]);
  const [entries, setEntries] = useState<DailySaleRow[]>([]);
  const [quality, setQuality] = useState<DataQuality | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Entry form state
  const [serviceDate, setServiceDate] = useState(new Date().toISOString().slice(0, 10));
  const [menuItemId, setMenuItemId] = useState<number>(1);
  const [mealSlot, setMealSlot] = useState("Breakfast");
  const [entryLoc, setEntryLoc] = useState(location === "All" ? "Chennai" : location);
  const [sourceType, setSourceType] = useState("College Canteens");
  const [sourceName, setSourceName] = useState("Campus Canteen Daily Log");
  const [prepared, setPrepared] = useState("120");
  const [sold, setSold] = useState("112");
  const [leftover, setLeftover] = useState("8");
  const [dayType, setDayType] = useState("Weekday");
  const [eventFlag, setEventFlag] = useState("None");
  const [weatherCond, setWeatherCond] = useState("Clear");
  const [tempC, setTempC] = useState("30.0");
  const [rainMm, setRainMm] = useState("0.0");
  const [notes, setNotes] = useState("");

  // CSV state
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [replaceExisting, setReplaceExisting] = useState(true);
  const [busy, setBusy] = useState(false);

  const loadAll = async () => {
    try {
      const [items, rows, qual] = await Promise.all([
        apiRequest<MenuItem[]>("/menu"),
        apiRequest<DailySaleRow[]>(`/data/entries?location=${encodeURIComponent(location)}&limit=100`),
        apiRequest<DataQuality>(`/data/quality?location=${encodeURIComponent(location)}`),
      ]);
      setMenuItems(items);
      if (items.length > 0 && !items.find((i) => i.id === menuItemId)) {
        setMenuItemId(items[0].id);
        setMealSlot(items[0].default_meal_slot);
      }
      setEntries(rows);
      setQuality(qual);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load data collection records.");
    }
  };

  useEffect(() => {
    loadAll();
    if (location !== "All") setEntryLoc(location);
  }, [location]);

  const handleSaveEntry = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);
    setBusy(true);
    try {
      const saved = await apiRequest<DailySaleRow>("/data/entries", {
        method: "POST",
        body: JSON.stringify({
          service_date: serviceDate,
          meal_slot: mealSlot,
          menu_item_id: Number(menuItemId),
          location: entryLoc,
          source_type: sourceType,
          source_name: sourceName,
          units_prepared: Number(prepared),
          units_sold: Number(sold),
          leftover_units: Number(leftover),
          day_type: dayType,
          event_flag: eventFlag,
          weather_condition: weatherCond,
          temperature_c: tempC ? Number(tempC) : null,
          rainfall_mm: rainMm ? Number(rainMm) : 0,
          notes: notes || null,
        }),
      });
      setStatusMsg(
        `Saved ${saved.item_name} (${saved.service_date}) — Validation: ${saved.validation_status.toUpperCase()}`
      );
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save entry");
    } finally {
      setBusy(false);
    }
  };

  const handleCsvUpload = async () => {
    if (!csvFile) return;
    setErrorMsg(null);
    setStatusMsg(null);
    setBusy(true);
    try {
      const form = new FormData();
      form.append("file", csvFile);
      form.append("source_type", sourceType);
      form.append("source_name", sourceName);
      form.append("location", entryLoc);
      form.append("replace_existing", String(replaceExisting));
      const res = await apiRequest<{
        imported_rows: number;
        reconciliation_mismatches: number;
        censored_rows_detected: number;
        errors: string[];
      }>("/data/import-csv", {
        method: "POST",
        body: form,
      });
      setStatusMsg(
        `Imported ${res.imported_rows} rows • Mismatches: ${res.reconciliation_mismatches} • Censored stock-outs: ${res.censored_rows_detected}`
      );
      if (res.errors.length > 0) {
        setErrorMsg(res.errors.join(" | "));
      }
      setCsvFile(null);
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "CSV import failed");
    } finally {
      setBusy(false);
    }
  };

  const handleLoadBenchmark = async () => {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await apiRequest<{
        imported_rows: number;
        censored_rows_detected: number;
      }>("/data/import-benchmark", { method: "POST" });
      setStatusMsg(
        `Loaded ${res.imported_rows} Chennai Campus Canteen Reference Log records (${res.censored_rows_detected} stock-out censored days detected).`
      );
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load benchmark CSV");
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (id: number) => {
    setErrorMsg(null);
    try {
      await apiRequest(`/data/entries/${id}`, { method: "DELETE" });
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to delete entry.");
    }
  };

  const prepNum = Number(prepared || 0);
  const soldNum = Number(sold || 0);
  const leftNum = Number(leftover || 0);
  const equationOk = prepNum === soldNum + leftNum;

  return (
    <div className="space-y-6">
      {statusMsg && (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-900">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-700" />
          <span>{statusMsg}</span>
        </div>
      )}
      {errorMsg && (
        <div className="flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Module 3: Data Validation & Quality Score */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <Card>
          <CardContent className="pt-4">
            <div className="text-xs text-slate-500">Data Quality Score</div>
            <div className="mt-1 text-2xl font-bold text-emerald-700">
              {quality?.data_quality_score ?? 100}%
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-4">
            <div className="text-xs text-slate-500">Valid Reconciled</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">
              {quality?.valid_records ?? 0}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-4">
            <div className="text-xs text-slate-500">Equation Mismatches</div>
            <div className="mt-1 text-2xl font-bold text-rose-600">
              {quality?.invalid_records ?? 0}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-4">
            <div className="text-xs text-slate-500">Missing Metadata</div>
            <div className="mt-1 text-2xl font-bold text-amber-600">
              {quality?.missing_data_records ?? 0}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-4">
            <div className="text-xs text-slate-500">Censored Stock-Outs</div>
            <div className="mt-1 text-2xl font-bold text-amber-700">
              {quality?.censored_stockout_records ?? 0}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Entry Form + CSV Upload */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader>
            <CardTitle>Daily Canteen Data Entry (FR-01 Reconciliation)</CardTitle>
            <CardDescription>
              Verifies <code className="rounded bg-slate-100 px-1">prepared = sold + leftover</code> and flags stock-outs automatically
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSaveEntry} className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Service Date</label>
                <Input type="date" value={serviceDate} onChange={(e) => setServiceDate(e.target.value)} required />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Menu Item (Indian Catalog)</label>
                <Select
                  value={menuItemId}
                  onChange={(e) => {
                    const id = Number(e.target.value);
                    setMenuItemId(id);
                    const found = menuItems.find((m) => m.id === id);
                    if (found) setMealSlot(found.default_meal_slot);
                  }}
                >
                  {menuItems.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name} ({m.category} • {m.price_band})
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Meal Slot</label>
                <Select value={mealSlot} onChange={(e) => setMealSlot(e.target.value)}>
                  <option>Breakfast</option>
                  <option>Lunch</option>
                  <option>Snacks</option>
                  <option>Beverages</option>
                </Select>
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Quantity Prepared</label>
                <Input type="number" min="0" value={prepared} onChange={(e) => setPrepared(e.target.value)} required />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Quantity Sold</label>
                <Input type="number" min="0" value={sold} onChange={(e) => setSold(e.target.value)} required />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Quantity Leftover</label>
                <Input type="number" min="0" value={leftover} onChange={(e) => setLeftover(e.target.value)} required />
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Location</label>
                <Select value={entryLoc} onChange={(e) => setEntryLoc(e.target.value)}>
                  {["Chennai", "Bengaluru", "Hyderabad", "Mumbai", "Delhi", "Coimbatore", "Salem"].map((l) => (
                    <option key={l}>{l}</option>
                  ))}
                </Select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Source Category</label>
                <Select value={sourceType} onChange={(e) => setSourceType(e.target.value)}>
                  {[
                    "College Canteens",
                    "University Cafeterias",
                    "Railway Station Food Courts",
                    "Campus Messes",
                    "Corporate Cafeterias",
                    "Food Court Daily Sales Logs",
                  ].map((s) => (
                    <option key={s}>{s}</option>
                  ))}
                </Select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Source Name</label>
                <Input value={sourceName} onChange={(e) => setSourceName(e.target.value)} required />
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Day Type</label>
                <Select value={dayType} onChange={(e) => setDayType(e.target.value)}>
                  {["Weekday", "Weekend", "Exam", "Festival", "Public Holiday", "College Event", "Sports Meet", "Semester Reopening", "Convocation", "Closure"].map((d) => (
                    <option key={d}>{d}</option>
                  ))}
                </Select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Weather & Temp (°C)</label>
                <div className="flex gap-2">
                  <Select value={weatherCond} onChange={(e) => setWeatherCond(e.target.value)}>
                    <option>Clear</option>
                    <option>Cloudy</option>
                    <option>Humid</option>
                    <option>Light Rain</option>
                    <option>Rainy</option>
                  </Select>
                  <Input type="number" step="0.1" value={tempC} onChange={(e) => setTempC(e.target.value)} className="w-24" />
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Event Flag / Notes</label>
                <Input value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="e.g. Sold out early / Disposal note" />
              </div>

              <div className="sm:col-span-3 flex flex-wrap items-center justify-between gap-3 pt-2">
                <div className="text-xs">
                  Reconciliation Preview:{" "}
                  {equationOk ? (
                    <Badge variant="success">
                      {prepNum} = {soldNum} + {leftNum} (Balanced)
                    </Badge>
                  ) : (
                    <Badge variant="danger">
                      {prepNum} != {soldNum} + {leftNum} (Will Flag Mismatch)
                    </Badge>
                  )}
                </div>
                <Button type="submit" disabled={busy}>
                  <Plus className="h-4 w-4" />
                  Save Daily Log
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>CSV Bulk Import & Export</CardTitle>
            <CardDescription>
              Build your real Indian canteen dataset over time via standardized CSV logs
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-4 text-xs">
              <label className="mb-2 block font-medium text-slate-700">Upload Canteen CSV File</label>
              <input
                type="file"
                accept=".csv"
                onChange={(e) => setCsvFile(e.target.files?.[0] || null)}
                className="block w-full text-xs text-slate-600 file:mr-3 file:rounded-md file:border-0 file:bg-emerald-700 file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-white hover:file:bg-emerald-800"
              />
              <label className="mt-2.5 flex items-center gap-2 text-xs text-slate-700">
                <input
                  type="checkbox"
                  checked={replaceExisting}
                  onChange={(e) => setReplaceExisting(e.target.checked)}
                  className="rounded border-slate-300 text-emerald-700"
                />
                Replace previous dataset (forecast only items in this CSV)
              </label>
              <Button
                className="mt-3 w-full"
                onClick={handleCsvUpload}
                disabled={!csvFile || busy}
              >
                <Upload className="h-4 w-4" />
                Import CSV & Refresh Forecasts
              </Button>
            </div>

            <div className="grid grid-cols-1 gap-2">
              <Button
                variant="outline"
                onClick={async () => {
                  setErrorMsg(null);
                  try {
                    await apiDownload("/data/template", "smart_canteen_import_template.csv");
                  } catch (err) {
                    setErrorMsg(err instanceof Error ? err.message : "Failed to download template.");
                  }
                }}
              >
                <Download className="h-4 w-4" />
                Download CSV Import Template
              </Button>
              <Button
                variant="outline"
                onClick={async () => {
                  setErrorMsg(null);
                  try {
                    await apiDownload(`/data/export-csv?location=${encodeURIComponent(location)}`, "smart_canteen_sales_export.csv");
                  } catch (err) {
                    setErrorMsg(err instanceof Error ? err.message : "Failed to export CSV.");
                  }
                }}
              >
                <Download className="h-4 w-4" />
                Export Validated Sales CSV
              </Button>
              <Button
                variant="secondary"
                onClick={handleLoadBenchmark}
                disabled={busy}
              >
                <Sparkles className="h-4 w-4 text-emerald-700" />
                Load 42-Day Chennai Reference Log
              </Button>
              <Button
                variant="destructive"
                onClick={async () => {
                  setBusy(true);
                  setErrorMsg(null);
                  try {
                    await apiRequest("/data/clear", { method: "DELETE" });
                    setStatusMsg("Cleared all sales and stale forecast records.");
                    await loadAll();
                  } catch (err) {
                    setErrorMsg(err instanceof Error ? err.message : "Failed to clear dataset.");
                  } finally {
                    setBusy(false);
                  }
                }}
                disabled={busy}
              >
                <Trash2 className="h-4 w-4" />
                Clear Sales & Stale Forecasts
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Reconciled Item Ledger Table */}
      <Card>
        <CardHeader>
          <CardTitle>Reconciled Item Ledger & Data Provenance</CardTitle>
          <CardDescription>
            Shows source metadata, reconciliation status, and stock-out censoring detection
          </CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="py-2 pr-3">Date</th>
                <th className="py-2 pr-3">Item / Slot</th>
                <th className="py-2 pr-3">Source & Hub</th>
                <th className="py-2 pr-3">Prep / Sold / Left</th>
                <th className="py-2 pr-3">Validation</th>
                <th className="py-2 pr-3">Censoring & Est. Demand</th>
                <th className="py-2 pr-3">Origin</th>
                <th className="py-2 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {entries.map((row) => (
                <tr key={row.id} className="hover:bg-slate-50">
                  <td className="py-2.5 pr-3 font-medium text-slate-900">{row.service_date}</td>
                  <td className="py-2.5 pr-3">
                    <div className="font-semibold text-slate-900">{row.item_name}</div>
                    <div className="text-slate-500">{row.meal_slot} • {row.day_type}</div>
                  </td>
                  <td className="py-2.5 pr-3">
                    <div className="text-slate-800">{row.source_name}</div>
                    <div className="text-slate-500">{row.source_type} • {row.location}</div>
                  </td>
                  <td className="py-2.5 pr-3 font-mono">
                    {row.units_prepared} / {row.units_sold} / {row.leftover_units}
                  </td>
                  <td className="py-2.5 pr-3">
                    <Badge variant={row.is_reconciled ? "success" : "danger"}>
                      {row.validation_status}
                    </Badge>
                  </td>
                  <td className="py-2.5 pr-3">
                    {row.is_stockout_censored ? (
                      <Badge variant="warning">
                        Censored → {row.estimated_true_demand.toFixed(1)}
                      </Badge>
                    ) : (
                      <span className="text-slate-500">{row.estimated_true_demand.toFixed(1)} (Uncensored)</span>
                    )}
                  </td>
                  <td className="py-2.5 pr-3">
                    <DataOriginBadge origin={row.data_origin} />
                  </td>
                  <td className="py-2.5 text-right">
                    <button
                      onClick={() => handleDelete(row.id)}
                      className="rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                      title="Delete entry"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </td>
                </tr>
              ))}
              {entries.length === 0 && (
                <tr>
                  <td colSpan={8} className="py-8 text-center text-slate-400">
                    No records yet. Add a daily log or import a CSV above.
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
