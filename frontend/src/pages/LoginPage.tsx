import React, { useState } from "react";
import { motion } from "framer-motion";
import { ShieldCheck, Utensils } from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input } from "@/components/ui/primitives";

export function LoginPage() {
  const { login } = useAuth();
  const [email, setEmail] = useState("admin@smartcanteen.in");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-slate-900 via-emerald-950 to-slate-900 p-4">
      <motion.div
        initial={{ opacity: 0, y: 18 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.35 }}
        className="w-full max-w-md"
      >
        <Card className="border-slate-800 bg-white/95 shadow-2xl">
          <CardHeader className="text-center">
            <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-emerald-700 text-white shadow">
              <Utensils className="h-6 w-6" />
            </div>
            <CardTitle className="text-xl">Smart Canteen Food Waste Planner</CardTitle>
            <CardDescription>
              Indian Canteen Demand Forecasting & Decision Analytics (SRS ML-05)
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-4">
              {error && (
                <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                  {error}
                </div>
              )}
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Administrator / Manager Email
                </label>
                <Input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="admin@smartcanteen.in"
                  required
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Password
                </label>
                <Input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  required
                />
              </div>
              <Button type="submit" className="w-full" disabled={submitting}>
                {submitting ? "Logging in..." : "LOG IN"}
              </Button>
            </form>

            <div className="mt-5 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
              <div className="flex items-center gap-1.5 font-semibold text-slate-800">
                <ShieldCheck className="h-4 w-4 text-emerald-700" />
                Default Bootstrap Credentials (Configurable via .env)
              </div>
              <div className="mt-1">
                Email: <code className="rounded bg-slate-200 px-1">admin@smartcanteen.in</code>
              </div>
              <div className="mt-0.5">
                Password: <code className="rounded bg-slate-200 px-1">Admin@SmartCanteen2026</code>
              </div>
            </div>
          </CardContent>
        </Card>
      </motion.div>
    </div>
  );
}
