import { useState } from "react";
import { AuthProvider, useAuth } from "@/contexts/AuthContext";
import { Layout, type NavTab } from "@/components/Layout";
import { LoginPage } from "@/pages/LoginPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { DataCollectionPage } from "@/pages/DataCollectionPage";
import { ForecastingPage } from "@/pages/ForecastingPage";
import { OptimizationPage } from "@/pages/OptimizationPage";
import { EventsWeatherPage } from "@/pages/EventsWeatherPage";
import { ReportsAdminPage } from "@/pages/ReportsAdminPage";

function AppShell() {
  const { user, loading } = useAuth();
  const [activeTab, setActiveTab] = useState<NavTab>("dashboard");
  const [location, setLocation] = useState<string>("All");

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-500">
        Initializing Smart Canteen Food Waste Planner...
      </div>
    );
  }

  if (!user) {
    return <LoginPage />;
  }

  return (
    <Layout
      activeTab={activeTab}
      onTabChange={setActiveTab}
      location={location}
      onLocationChange={setLocation}
    >
      {activeTab === "dashboard" && (
        <DashboardPage location={location} onNavigate={setActiveTab} />
      )}
      {activeTab === "data" && <DataCollectionPage location={location} />}
      {activeTab === "forecast" && <ForecastingPage location={location} />}
      {activeTab === "optimization" && <OptimizationPage location={location} />}
      {activeTab === "events" && <EventsWeatherPage location={location} />}
      {activeTab === "reports" && <ReportsAdminPage location={location} />}
    </Layout>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <AppShell />
    </AuthProvider>
  );
}
