import React, { useEffect, useState } from "react";
import { Calendar, CloudRain, Plus, RefreshCw, XCircle } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Select } from "@/components/ui/primitives";

interface EventItem {
  id: number;
  title: string;
  event_type: string;
  festival_name: string | null;
  event_date: string;
  end_date: string;
  location: string;
  demand_multiplier: number;
  is_active: boolean;
  is_cancelled: boolean;
  source: string;
  notes: string | null;
}

interface WeatherItem {
  id: number;
  location: string;
  weather_date: string;
  meal_slot: string;
  temperature_c: number;
  humidity_pct: number;
  rainfall_mm: number;
  weather_condition: string;
  source: string;
  fetched_at: string;
}

export function EventsWeatherPage({ location }: { location: string }) {
  const [events, setEvents] = useState<EventItem[]>([]);
  const [weather, setWeather] = useState<WeatherItem[]>([]);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Event form
  const [title, setTitle] = useState("");
  const [eventType, setEventType] = useState("College Event");
  const [eventDate, setEventDate] = useState(() => {
    const d = new Date();
    d.setDate(d.getDate() + 1);
    return d.toISOString().slice(0, 10);
  });
  const [evLoc, setEvLoc] = useState(location === "All" ? "Chennai" : location);
  const [multiplier, setMultiplier] = useState("1.35");

  // Weather form
  const [wDate, setWDate] = useState(new Date().toISOString().slice(0, 10));
  const [wLoc, setWLoc] = useState(location === "All" ? "Chennai" : location);
  const [tempC, setTempC] = useState("29.5");
  const [humidity, setHumidity] = useState("70");
  const [rainMm, setRainMm] = useState("0");
  const [wCond, setWCond] = useState("Clear");

  const loadAll = async () => {
    try {
      const [evs, ws] = await Promise.all([
        apiRequest<EventItem[]>("/events"),
        apiRequest<WeatherItem[]>(`/weather?location=${encodeURIComponent(location)}`),
      ]);
      setEvents(evs);
      setWeather(ws);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load events and weather.");
    }
  };

  useEffect(() => {
    loadAll();
    if (location !== "All") {
      setEvLoc(location);
      setWLoc(location);
    }
  }, [location]);

  const handleCreateEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatusMsg(null);
    setErrorMsg(null);
    try {
      const res = await apiRequest<{ event: EventItem; recalculated_forecasts_count: number }>("/events", {
        method: "POST",
        body: JSON.stringify({
          title,
          event_type: eventType,
          event_date: eventDate,
          location: evLoc,
          demand_multiplier: Number(multiplier),
        }),
      });
      setStatusMsg(
        `Event '${res.event.title}' created. Automatically recalculated ${res.recalculated_forecasts_count} forecast records.`
      );
      setTitle("");
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to create event.");
    }
  };

  const handleCancelEvent = async (ev: EventItem) => {
    setStatusMsg(null);
    setErrorMsg(null);
    try {
      const res = await apiRequest<{ event: EventItem; recalculated_forecasts_count: number }>(
        `/events/${ev.id}/cancel`,
        { method: "POST" }
      );
      setStatusMsg(
        `AT-02: Cancelled '${ev.title}' (${ev.event_date}). Automatically adjusted ${res.recalculated_forecasts_count} forecasts & preparation quantities.`
      );
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to cancel event.");
    }
  };

  const handleFetchOpenWeather = async () => {
    setStatusMsg(null);
    setErrorMsg(null);
    try {
      const res = await apiRequest<{ status: string; message: string }>("/weather/fetch-openweather", {
        method: "POST",
        body: JSON.stringify({ location: wLoc, target_date: wDate }),
      });
      if (res.status === "api_key_missing") {
        setErrorMsg(res.message);
      } else {
        setStatusMsg(res.message);
      }
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "OpenWeather fetch failed");
    }
  };

  const handleLogWeather = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatusMsg(null);
    setErrorMsg(null);
    try {
      await apiRequest("/weather", {
        method: "POST",
        body: JSON.stringify({
          location: wLoc,
          weather_date: wDate,
          meal_slot: "All",
          temperature_c: Number(tempC),
          humidity_pct: Number(humidity),
          rainfall_mm: Number(rainMm),
          weather_condition: wCond,
        }),
      });
      setStatusMsg(`Logged weather observation for ${wLoc} on ${wDate}.`);
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to log weather observation.");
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
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
          {errorMsg}
        </div>
      )}

      {/* Module 8: Events & Festival Calendar */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Calendar className="h-4 w-4 text-emerald-700" />
              Add Academic / Campus Event
            </CardTitle>
            <CardDescription>
              Updates or cancellations automatically trigger forecast recalculation (AT-02)
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreateEvent} className="space-y-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Event Title</label>
                <Input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g. Anna Univ Convocation / Mid-Sem Exams"
                  required
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Event Type</label>
                  <Select value={eventType} onChange={(e) => setEventType(e.target.value)}>
                    <option>College Event</option>
                    <option>Exam</option>
                    <option>Sports Meet</option>
                    <option>Convocation</option>
                    <option>Semester Reopening</option>
                    <option>Public Holiday</option>
                    <option>Festival</option>
                    <option>Closure</option>
                  </Select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Date</label>
                  <Input type="date" value={eventDate} onChange={(e) => setEventDate(e.target.value)} required />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Location</label>
                  <Select value={evLoc} onChange={(e) => setEvLoc(e.target.value)}>
                    <option>All</option>
                    {["Chennai", "Bengaluru", "Hyderabad", "Mumbai", "Delhi", "Coimbatore", "Salem"].map((l) => (
                      <option key={l}>{l}</option>
                    ))}
                  </Select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Demand Multiplier</label>
                  <Input
                    type="number"
                    step="0.05"
                    min="0"
                    max="2.5"
                    value={multiplier}
                    onChange={(e) => setMultiplier(e.target.value)}
                    required
                  />
                </div>
              </div>
              <Button type="submit" className="w-full">
                <Plus className="h-4 w-4" />
                Save Event & Update Forecasts
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card className="xl:col-span-2">
          <CardHeader>
            <CardTitle>Indian Festival & Campus Event Calendar</CardTitle>
            <CardDescription>
              Includes Pongal, Diwali, Holi, Eid, Navratri, Christmas, Onam, Tamil New Year & campus events
            </CardDescription>
          </CardHeader>
          <CardContent className="max-h-80 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2 pr-3">Date</th>
                  <th className="py-2 pr-3">Title</th>
                  <th className="py-2 pr-3">Type</th>
                  <th className="py-2 pr-3">Multiplier</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {events.map((ev) => (
                  <tr key={ev.id}>
                    <td className="py-2 pr-3 font-medium">{ev.event_date}</td>
                    <td className="py-2 pr-3">
                      <div className="font-semibold text-slate-900">{ev.title}</div>
                      <div className="text-slate-500">{ev.location} • {ev.source}</div>
                    </td>
                    <td className="py-2 pr-3">{ev.event_type}</td>
                    <td className="py-2 pr-3 font-mono">{ev.demand_multiplier.toFixed(2)}x</td>
                    <td className="py-2 pr-3">
                      {ev.is_cancelled ? (
                        <Badge variant="danger">Cancelled</Badge>
                      ) : (
                        <Badge variant="success">Active</Badge>
                      )}
                    </td>
                    <td className="py-2 text-right">
                      {!ev.is_cancelled && (
                        <Button size="sm" variant="outline" onClick={() => handleCancelEvent(ev)}>
                          <XCircle className="h-3.5 w-3.5 text-rose-600" />
                          Cancel Event
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      </div>

      {/* Module 9: Weather Integration */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <CloudRain className="h-4 w-4 text-sky-600" />
              Module 9: OpenWeather & Manual Log
            </CardTitle>
            <CardDescription>
              Temperature, humidity & rainfall feed directly into ML demand features
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <Button variant="outline" className="w-full" onClick={handleFetchOpenWeather}>
              <RefreshCw className="h-4 w-4" />
              Fetch Live OpenWeather ({wLoc})
            </Button>

            <form onSubmit={handleLogWeather} className="space-y-2.5 border-t border-slate-200 pt-3">
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">City</label>
                  <Select value={wLoc} onChange={(e) => setWLoc(e.target.value)}>
                    {["Chennai", "Bengaluru", "Hyderabad", "Mumbai", "Delhi", "Coimbatore", "Salem"].map((l) => (
                      <option key={l}>{l}</option>
                    ))}
                  </Select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Date</label>
                  <Input type="date" value={wDate} onChange={(e) => setWDate(e.target.value)} required />
                </div>
              </div>
              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Temp (°C)</label>
                  <Input type="number" step="0.1" value={tempC} onChange={(e) => setTempC(e.target.value)} required />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Humidity %</label>
                  <Input type="number" step="1" value={humidity} onChange={(e) => setHumidity(e.target.value)} required />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Rain (mm)</label>
                  <Input type="number" step="0.1" value={rainMm} onChange={(e) => setRainMm(e.target.value)} required />
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Condition</label>
                <Select value={wCond} onChange={(e) => setWCond(e.target.value)}>
                  <option>Clear</option>
                  <option>Cloudy</option>
                  <option>Humid</option>
                  <option>Light Rain</option>
                  <option>Rainy</option>
                  <option>Heavy Rain</option>
                </Select>
              </div>
              <Button type="submit" className="w-full">
                Save Weather Observation
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card className="xl:col-span-2">
          <CardHeader>
            <CardTitle>Weather Observations History</CardTitle>
            <CardDescription>Source-attributed weather telemetry used in demand models</CardDescription>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2 pr-3">Date</th>
                  <th className="py-2 pr-3">Location</th>
                  <th className="py-2 pr-3">Condition</th>
                  <th className="py-2 pr-3">Temp (°C)</th>
                  <th className="py-2 pr-3">Humidity</th>
                  <th className="py-2 pr-3">Rainfall</th>
                  <th className="py-2">Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {weather.map((w) => (
                  <tr key={w.id}>
                    <td className="py-2 pr-3 font-medium">{w.weather_date}</td>
                    <td className="py-2 pr-3">{w.location}</td>
                    <td className="py-2 pr-3">{w.weather_condition}</td>
                    <td className="py-2 pr-3">{w.temperature_c.toFixed(1)}°C</td>
                    <td className="py-2 pr-3">{w.humidity_pct.toFixed(0)}%</td>
                    <td className="py-2 pr-3">{w.rainfall_mm.toFixed(1)} mm</td>
                    <td className="py-2"><Badge variant="info">{w.source}</Badge></td>
                  </tr>
                ))}
                {weather.length === 0 && (
                  <tr>
                    <td colSpan={7} className="py-6 text-center text-slate-400">
                      No weather logs recorded yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
