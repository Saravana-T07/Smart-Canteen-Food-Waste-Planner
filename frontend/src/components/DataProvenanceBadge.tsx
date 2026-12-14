import { Badge } from "@/components/ui/primitives";

export function DataOriginBadge({ origin }: { origin: string }) {
  const norm = (origin || "historical").toLowerCase();
  if (norm === "override") {
    return <Badge variant="warning">Manager Override</Badge>;
  }
  if (norm === "forecast") {
    return <Badge variant="info">ML Forecast</Badge>;
  }
  if (norm === "actual") {
    return <Badge variant="success">Actual Demand (Live)</Badge>;
  }
  return <Badge variant="default">Historical Data</Badge>;
}

export function ProvenanceBanner({
  sources,
  dateStart,
  dateEnd,
}: {
  sources: Array<{
    source_type: string;
    source_name: string;
    location: string;
    last_collected_at: string;
  }>;
  dateStart: string | null;
  dateEnd: string | null;
}) {
  if (!sources || sources.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-4 py-3 text-xs text-slate-600">
        No daily canteen logs imported yet. Source provenance and collection dates will appear once real logs are recorded or imported.
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-emerald-200 bg-emerald-50/60 px-4 py-3 text-xs text-slate-700">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="font-semibold text-emerald-900">
          Dataset Provenance & Collection Transparency
        </div>
        {dateStart && dateEnd && (
          <span className="font-medium text-emerald-800">
            Observation Window: {dateStart} to {dateEnd}
          </span>
        )}
      </div>
      <div className="mt-2 flex flex-wrap gap-2">
        {sources.map((s, idx) => (
          <div
            key={`${s.source_name}-${idx}`}
            className="rounded-md border border-emerald-200 bg-white px-2.5 py-1 text-xs"
          >
            <span className="font-semibold text-slate-800">{s.source_name}</span>{" "}
            <span className="text-slate-500">({s.source_type} • {s.location})</span>{" "}
            <span className="text-emerald-700">
              • Collected: {new Date(s.last_collected_at).toLocaleDateString("en-IN")}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
