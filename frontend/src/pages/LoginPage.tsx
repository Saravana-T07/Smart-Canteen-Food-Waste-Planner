import React, { useState } from "react";
import { motion } from "framer-motion";
import { Eye, EyeOff, ShieldCheck, Utensils } from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input } from "@/components/ui/primitives";

export function LoginPage() {
  const { login } = useAuth();
  const [email, setEmail] = useState("admin@smartcanteen.in");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const cleanedEmail = email.trim();
    if (!cleanedEmail) {
      setError("Please enter your email address.");
      return;
    }
    if (!password) {
      setError("Please enter your password.");
      return;
    }
    setSubmitting(true);
    try {
      await login(cleanedEmail, password);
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
                  autoComplete="email"
                  required
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Password
                </label>
                <div className="relative">
                  <Input
                    type={showPassword ? "text" : "password"}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter your password"
                    autoComplete="current-password"
                    className="pr-9"
                    required
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                    aria-label={showPassword ? "Hide password" : "Show password"}
                  >
                    {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
              </div>
              <Button type="submit" className="w-full" disabled={submitting}>
                {submitting ? "Logging in..." : "LOG IN"}
              </Button>
            </form>

            {["localhost", "127.0.0.1"].includes(window.location.hostname) && (
              <div className="mt-5 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 font-semibold text-slate-800">
                    <ShieldCheck className="h-4 w-4 text-emerald-700" />
                    Default Local Credentials
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setEmail("admin@smartcanteen.in");
                      setPassword("Admin@SmartCanteen2026");
                      setError(null);
                    }}
                    className="rounded border border-emerald-300 bg-white px-2 py-0.5 text-[11px] font-medium text-emerald-700 hover:bg-emerald-50"
                  >
                    Fill Admin
                  </button>
                </div>
                <div className="mt-1">
                  Email: <code className="rounded bg-slate-200 px-1">admin@smartcanteen.in</code>
                </div>
                <div className="mt-0.5">
                  Password: <code className="rounded bg-slate-200 px-1">Admin@SmartCanteen2026</code>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </motion.div>
    </div>
  );
}
