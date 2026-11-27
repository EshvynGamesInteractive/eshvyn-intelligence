import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useAuth } from "@/lib/auth";
import { Shell } from "@/components/layout/Shell";
import { Skeleton } from "@/components/ui";
import { ForgotPassword, Login, Register, ResetPassword } from "@/pages/Login";
import { ASO, TrackedKeywords } from "@/pages/ASO";
import { Dashboard, Market } from "@/pages/Dashboard";
import { Alerts } from "@/pages/Alerts";
import { GameIQ } from "@/pages/GameIQ";
import { Steam, SteamGame } from "@/pages/Steam";
import { Discovery } from "@/pages/Discovery";
import { MyApps } from "@/pages/MyApps";
import { Overview } from "@/pages/Overview";
import { Charts } from "@/pages/Charts";
import { Explorer } from "@/pages/Explorer";
import { AppDetail } from "@/pages/AppDetail";
import { PublisherCompare, PublisherList, PublisherProfile } from "@/pages/Publishers";
import { Report } from "@/pages/Report";
import { RevenueModel } from "@/pages/RevenueModel";
import { DashboardView, DashboardsList } from "@/pages/CustomDashboards";
import { Compare, Pakistan, Trending } from "@/pages/Insights";
import { Activity, FeatureStatus, SavedSearches, Settings, Watchlists } from "@/pages/Workspace";
import { AdminAudit, AdminFlags, AdminJobs, AdminModels, AdminOverview, AdminProviders, AdminUsers } from "@/pages/admin/Admin";

function RequireAuth({ children, admin = false }: { children: React.ReactNode; admin?: boolean }) {
  const { user, loading, isAdmin } = useAuth();
  const loc = useLocation();
  if (loading) return <div className="p-8"><Skeleton className="h-10 w-64" /></div>;
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  if (admin && !isAdmin) return <Navigate to="/" replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route element={<RequireAuth><Shell /></RequireAuth>}>
        <Route index element={<Overview />} />
        <Route path="charts" element={<Charts />} />
        <Route path="aso" element={<ASO />} />
        <Route path="aso/tracking" element={<TrackedKeywords />} />
        <Route path="dashboard" element={<Dashboard />} />
        <Route path="market" element={<Market />} />
        <Route path="alerts" element={<Alerts />} />
        <Route path="game-iq" element={<GameIQ />} />
        <Route path="steam" element={<Steam />} />
        <Route path="steam/:id" element={<SteamGame />} />
        <Route path="search" element={<Discovery />} />
        <Route path="my-apps" element={<MyApps />} />
        <Route path="competitors" element={<MyApps kind="competitor" />} />
        <Route path="apps" element={<Explorer />} />
        <Route path="apps/:id" element={<AppDetail />} />
        <Route path="publishers" element={<PublisherList />} />
        <Route path="publishers/compare" element={<PublisherCompare />} />
        <Route path="publishers/:id" element={<PublisherProfile />} />
        <Route path="reports" element={<Report />} />
        <Route path="revenue" element={<RevenueModel />} />
        <Route path="dashboards" element={<DashboardsList />} />
        <Route path="dashboards/:id" element={<DashboardView />} />
        <Route path="trending" element={<Trending />} />
        <Route path="pakistan" element={<Pakistan />} />
        <Route path="compare" element={<Compare />} />
        <Route path="watchlists" element={<Watchlists />} />
        <Route path="saved-searches" element={<SavedSearches />} />
        <Route path="activity" element={<Activity />} />
        <Route path="settings" element={<Settings />} />
        <Route path="feature/:id" element={<FeatureStatus />} />
        <Route path="admin" element={<RequireAuth admin><AdminOverview /></RequireAuth>} />
        <Route path="admin/providers" element={<RequireAuth admin><AdminProviders /></RequireAuth>} />
        <Route path="admin/jobs" element={<RequireAuth admin><AdminJobs /></RequireAuth>} />
        <Route path="admin/users" element={<RequireAuth admin><AdminUsers /></RequireAuth>} />
        <Route path="admin/flags" element={<RequireAuth admin><AdminFlags /></RequireAuth>} />
        <Route path="admin/audit" element={<RequireAuth admin><AdminAudit /></RequireAuth>} />
        <Route path="admin/models" element={<RequireAuth admin><AdminModels /></RequireAuth>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
