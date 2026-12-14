import React, { useEffect, useState } from "react";
import { Download, FileSpreadsheet, FileText, Shield, UserPlus } from "lucide-react";
import { apiDownload, apiRequest } from "@/lib/api";
import { useAuth } from "@/contexts/AuthContext";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Select } from "@/components/ui/primitives";

interface UserRow {
  id: number;
  email: string;
  full_name: string;
  role: string;
  location: string;
  is_active: boolean;
}

interface AuditLogRow {
  id: number;
  action: string;
  entity_type: string;
  entity_id: string | null;
  user_email: string;
  details: Record<string, unknown>;
  created_at: string;
}

export function ReportsAdminPage({ location }: { location: string }) {
  const { user } = useAuth();
  const [users, setUsers] = useState<UserRow[]>([]);
  const [logs, setLogs] = useState<AuditLogRow[]>([]);
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [roleName, setRoleName] = useState("manager");
  const [userLoc, setUserLoc] = useState("Chennai");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const isAdminOrManager = user?.role === "admin" || user?.role === "manager";

  const loadAdminData = async () => {
    if (!isAdminOrManager) return;
    try {
      const [u, l] = await Promise.all([
        apiRequest<UserRow[]>("/auth/users"),
        apiRequest<AuditLogRow[]>("/auth/audit-logs?limit=40"),
      ]);
      setUsers(u);
      setLogs(l);
    } catch (error) {
      setErr(error instanceof Error ? error.message : "Failed to load admin data.");
    }
  };

  useEffect(() => {
    loadAdminData();
  }, [user?.role]);

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    setErr(null);
    try {
      await apiRequest("/auth/users", {
        method: "POST",
        body: JSON.stringify({
          email,
          full_name: fullName,
          password,
          role_name: roleName,
          location: userLoc,
        }),
      });
      setMsg(`Created user ${email} (${roleName}).`);
      setEmail("");
      setFullName("");
      setPassword("");
      await loadAdminData();
    } catch (error) {
      setErr(error instanceof Error ? error.message : "Failed to create user");
    }
  };

  return (
    <div className="space-y-6">
      {err && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
          {err}
        </div>
      )}
      {/* Module 12: PDF & Excel Reports */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileText className="h-4 w-4 text-rose-600" />
              Module 12: PDF Reports
            </CardTitle>
            <CardDescription>
              Download formatted PDF operational & evidence reports ({location})
            </CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            {[
              { id: "forecast", label: "Forecast Report (PDF)" },
              { id: "inventory", label: "Inventory & Reconciliation (PDF)" },
              { id: "waste", label: "Food Waste Report (PDF)" },
              { id: "cost", label: "Cost Analysis Report (PDF)" },
            ].map((r) => (
              <Button
                key={r.id}
                variant="outline"
                onClick={async () => {
                  setErr(null);
                  try {
                    await apiDownload(
                      `/reports/pdf/${r.id}?location=${encodeURIComponent(location)}`,
                      `smart_canteen_${r.id}_report.pdf`
                    );
                  } catch (error) {
                    setErr(error instanceof Error ? error.message : "Failed to download PDF report.");
                  }
                }}
              >
                <Download className="h-4 w-4" />
                {r.label}
              </Button>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileSpreadsheet className="h-4 w-4 text-emerald-700" />
              Module 12: Excel Workbooks (.xlsx)
            </CardTitle>
            <CardDescription>
              Multi-sheet Excel exports for audits, mentor verification & monthly summaries
            </CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-2.5">
            {[
              { id: "daily_sales", label: "Daily Sales & Reconciliation Ledger (.xlsx)" },
              { id: "monthly_summary", label: "Monthly Summary & Waste Analytics (.xlsx)" },
              { id: "ml_predictions", label: "ML Predictions, Overrides & Stockout Warnings (.xlsx)" },
            ].map((x) => (
              <Button
                key={x.id}
                variant="outline"
                onClick={async () => {
                  setErr(null);
                  try {
                    await apiDownload(
                      `/reports/excel/${x.id}?location=${encodeURIComponent(location)}`,
                      `smart_canteen_${x.id}.xlsx`
                    );
                  } catch (error) {
                    setErr(error instanceof Error ? error.message : "Failed to download Excel export.");
                  }
                }}
              >
                <Download className="h-4 w-4" />
                {x.label}
              </Button>
            ))}
          </CardContent>
        </Card>
      </div>

      {/* Module 1: User & Role Management */}
      {isAdminOrManager && (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
          {user?.role === "admin" && (
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <UserPlus className="h-4 w-4 text-emerald-700" />
                  Create Staff / Manager Account
                </CardTitle>
                <CardDescription>RBAC roles: admin, manager, operator, viewer</CardDescription>
              </CardHeader>
              <CardContent>
                {msg && <div className="mb-3 rounded bg-emerald-50 p-2 text-xs text-emerald-800">{msg}</div>}
                {err && <div className="mb-3 rounded bg-rose-50 p-2 text-xs text-rose-800">{err}</div>}
                <form onSubmit={handleCreateUser} className="space-y-2.5">
                  <Input
                    type="email"
                    placeholder="manager@canteen.in"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                  />
                  <Input
                    placeholder="Full Name"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    required
                  />
                  <Input
                    type="password"
                    placeholder="Password (min 6 chars)"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                  />
                  <div className="grid grid-cols-2 gap-2">
                    <Select value={roleName} onChange={(e) => setRoleName(e.target.value)}>
                      <option value="manager">manager</option>
                      <option value="operator">operator</option>
                      <option value="viewer">viewer</option>
                      <option value="admin">admin</option>
                    </Select>
                    <Select value={userLoc} onChange={(e) => setUserLoc(e.target.value)}>
                      {["Chennai", "Bengaluru", "Hyderabad", "Mumbai", "Delhi", "Coimbatore", "Salem"].map((l) => (
                        <option key={l}>{l}</option>
                      ))}
                    </Select>
                  </div>
                  <Button type="submit" className="w-full">Create Account</Button>
                </form>
              </CardContent>
            </Card>
          )}

          <Card className={user?.role === "admin" ? "xl:col-span-2" : "xl:col-span-3"}>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Shield className="h-4 w-4 text-slate-700" />
                Active Users & Roles
              </CardTitle>
              <CardDescription>JWT-authenticated users with location & role permissions</CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2 pr-3">Name</th>
                    <th className="py-2 pr-3">Email</th>
                    <th className="py-2 pr-3">Role</th>
                    <th className="py-2 pr-3">Location</th>
                    <th className="py-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td className="py-2 pr-3 font-medium">{u.full_name}</td>
                      <td className="py-2 pr-3 text-slate-600">{u.email}</td>
                      <td className="py-2 pr-3"><Badge variant="info">{u.role}</Badge></td>
                      <td className="py-2 pr-3">{u.location}</td>
                      <td className="py-2">
                        <Badge variant={u.is_active ? "success" : "danger"}>
                          {u.is_active ? "Active" : "Disabled"}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Audit Logs */}
      {isAdminOrManager && (
        <Card>
          <CardHeader>
            <CardTitle>System Audit Logs</CardTitle>
            <CardDescription>Immutable log of logins, CSV imports, ML runs, event updates, and overrides</CardDescription>
          </CardHeader>
          <CardContent className="max-h-80 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2 pr-3">Timestamp</th>
                  <th className="py-2 pr-3">Action</th>
                  <th className="py-2 pr-3">User</th>
                  <th className="py-2 pr-3">Entity</th>
                  <th className="py-2">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {logs.map((l) => (
                  <tr key={l.id}>
                    <td className="py-2 pr-3 text-slate-500">{new Date(l.created_at).toLocaleString("en-IN")}</td>
                    <td className="py-2 pr-3 font-semibold text-slate-800">{l.action}</td>
                    <td className="py-2 pr-3 text-slate-600">{l.user_email}</td>
                    <td className="py-2 pr-3">{l.entity_type} {l.entity_id ? `#${l.entity_id}` : ""}</td>
                    <td className="py-2 font-mono text-[11px] text-slate-500">
                      {JSON.stringify(l.details)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
