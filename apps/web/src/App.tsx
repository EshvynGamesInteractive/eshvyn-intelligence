import { Advertising } from "./pages/Advertising";
import { Usage } from "./pages/Usage";
import { Monetization } from "./pages/Monetization";
import { LiveOps } from "./pages/LiveOps";
import { PcConsole } from "./pages/PcConsole";
import { TrendFinder } from "./pages/TrendFinder";
import { Audience, Retail, Web } from "./pages/IntelData";
import { Assistant, GenAI } from "./pages/GenAI";
import { SdkIntel } from "./pages/SdkIntel";
import { DigitalAds } from "./pages/DigitalAds";
import { PkDevelopers, PkPublishers } from "./pages/PkStudios";
import { AsoRecommendations, DescriptionAnalysis, IconAnalysis, KeywordDownloads, KeywordOpportunities, KeywordTraffic, ListingAudit, MetadataOptimization, ScreenshotAnalysis, SearchAdsIntel } from "./pages/AsoIntel";
import { PublisherAds, PublisherCountries, PublisherGrowth, PublisherMarketShare, PublisherRevenue, PublisherSection } from "./pages/PublisherIntel";
import { AcquisitionSources, CountryPerformance, MarketGrowth, MarketSegments, MarketSize, RevenueGrowth, StoreFeaturing } from "./pages/StoreIntel";
import { AppSection, MarketShare, RevenuePerDownload, SdkIntelligence } from "./pages/AppIntel";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useAuth } from "@/lib/auth";
import { Shell } from "@/components/layout/Shell";
import { Skeleton } from "@/components/ui";
import { ForgotPassword, Login, Register, ResetPassword } from "@/pages/Login";
import { ASO, TrackedKeywords } from "@/pages/ASO";
import { Dashboard, Market } from "@/pages/Dashboard";
import { Alerts } from "@/pages/Alerts";
import { GameIQ } from "@/pages/GameIQ";
import { GameIQPages } from "@/pages/GameIQPages";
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
        <Route path="advertising/:section" element={<Advertising />} />
        <Route path="advertising" element={<Advertising />} />
        <Route path="usage/:section" element={<Usage />} />
        <Route path="monetization/:section" element={<Monetization />} />
        <Route path="liveops/:section" element={<LiveOps />} />
        <Route path="pc/:section" element={<PcConsole />} />
        <Route path="trends" element={<Navigate to="/trends/best" replace />} />
        <Route path="web/:section" element={<Web />} />
        <Route path="audience/:section" element={<Audience />} />
        <Route path="retail/:section" element={<Retail />} />
        <Route path="genai/:section" element={<GenAI />} />
        <Route path="assistant/:section" element={<Assistant />} />
        <Route path="sdk/:section" element={<SdkIntel />} />
        <Route path="digital-ads/:section" element={<DigitalAds />} />
        <Route path="trends/:section" element={<TrendFinder />} />
        <Route path="usage" element={<Usage />} />
        <Route path="charts" element={<Charts />} />
        <Route path="aso" element={<ASO />} />
        <Route path="aso/tracking" element={<TrackedKeywords />} />
        <Route path="aso/traffic" element={<KeywordTraffic />} />
        <Route path="aso/opportunities" element={<KeywordOpportunities />} />
        <Route path="aso/keyword-downloads" element={<KeywordDownloads />} />
        <Route path="aso/search-ads" element={<SearchAdsIntel />} />
        <Route path="aso/listing" element={<ListingAudit />} />
        <Route path="aso/metadata" element={<MetadataOptimization />} />
        <Route path="aso/description" element={<DescriptionAnalysis />} />
        <Route path="aso/icon" element={<IconAnalysis />} />
        <Route path="aso/screenshots" element={<ScreenshotAnalysis />} />
        <Route path="aso/recommendations" element={<AsoRecommendations />} />
        <Route path="dashboard" element={<Dashboard />} />
        <Route path="market" element={<Market />} />
        <Route path="alerts" element={<Alerts />} />
        <Route path="game-iq" element={<GameIQ />} />
        <Route path="game-iq/:section" element={<GameIQPages />} />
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
        <Route path="pakistan/publishers" element={<PkPublishers />} />
        <Route path="pakistan/developers" element={<PkDevelopers />} />
        <Route path="compare" element={<Compare />} />
        <Route path="watchlists" element={<Watchlists />} />
        <Route path="saved-searches" element={<SavedSearches />} />
        <Route path="activity" element={<Activity />} />
        <Route path="settings" element={<Settings />} />
        <Route path="revenue-per-download" element={<RevenuePerDownload />} />
        <Route path="market-share" element={<MarketShare />} />
        <Route path="sdk-intelligence" element={<SdkIntelligence />} />
        <Route path="app-intel/:section" element={<AppSection />} />
        <Route path="store-featuring" element={<StoreFeaturing />} />
        <Route path="publisher-revenue" element={<PublisherRevenue />} />
        <Route path="publisher-growth" element={<PublisherGrowth />} />
        <Route path="publisher-market-share" element={<PublisherMarketShare />} />
        <Route path="publisher-countries" element={<PublisherCountries />} />
        <Route path="publisher-ads" element={<PublisherAds />} />
        <Route path="publisher-intel/:section" element={<PublisherSection />} />
        <Route path="country-performance" element={<CountryPerformance />} />
        <Route path="market-size" element={<MarketSize />} />
        <Route path="market-growth" element={<MarketGrowth />} />
        <Route path="revenue-growth" element={<RevenueGrowth />} />
        <Route path="market-segments" element={<MarketSegments />} />
        <Route path="acquisition-sources" element={<AcquisitionSources />} />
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
