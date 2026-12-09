export const webViews: Record<string, string> = {
  explorer: 'Website Explorer', overview: 'Website Overview', visits: 'Website Visits', visitors: 'Unique Visitors',
  'visits-per-user': 'Visits Per User', growth: 'Website Traffic Growth', mobile: 'Mobile Traffic', desktop: 'Desktop Traffic',
  referrals: 'Referral Sources', organic: 'Organic Search Traffic', paid: 'Paid Search Traffic', geography: 'Traffic Geography',
  conversions: 'Conversion Paths', 'web-vs-app': 'Web and App Comparison', 'ai-referrals': 'AI Referral Traffic', compare: 'Competitor Website Comparison',
};

export const audienceViews: Record<string, string> = {
  overview: 'Audience Overview', demographics: 'Audience Demographics', interests: 'Audience Interests', segments: 'Audience Segments',
  overlap: 'Audience Overlap', 'cross-app': 'Cross-App Behavior', 'cross-platform': 'Cross-Platform Behavior',
  competitors: 'Competitor Audiences', 'ad-exposure': 'Advertising Exposure', geography: 'Geographic Distribution',
  reach: 'Audience Reach', campaigns: 'Campaign Audience Insights',
};

export const retailViews: Record<string, string> = {
  overview: 'Retail Media Overview', retailers: 'Retailer Explorer', brands: 'Brand Explorer', products: 'Product Advertising',
  creatives: 'Retail Advertising Creatives', onsite: 'Onsite Advertising', offsite: 'Offsite Advertising',
  'co-branded': 'Co-Branded Advertising', sov: 'Retail Share of Voice', search: 'Retail Search Intelligence', compare: 'Brand Comparison (Retail)',
};

export const genaiViews: Record<string, string> = {
  overview: 'AI Platform Overview', referrals: 'AI Referral Traffic', platforms: 'AI Platform Comparison',
  visibility: 'AI Brand Visibility', prompts: 'AI Prompt Insights', categories: 'AI Category Intelligence', trends: 'AI Traffic Trends',
};

export const assistantViews: Record<string, string> = {
  opportunities: 'Opportunity Generator', roadmap: 'Roadmap Generator',
};

export const sdkViews: Record<string, string> = {
  explorer: 'SDK Explorer', details: 'SDK Details', versions: 'SDK Version Tracking', adoption: 'SDK Adoption Trends',
  'market-share': 'SDK Market Share', apps: 'Apps Using SDK', compare: 'SDK Competitor Comparison',
  timeline: 'SDK Integration Timeline', engines: 'Game Engine Distribution', mediation: 'Mediation Platform Distribution',
};

/** Digital advertising channel pages: comma-separated terms matched against an ad's network, placement and publisher. */
export const digitalViews: Record<string, { title: string; channel?: string; explain?: string }> = {
  overview: { title: 'Digital Advertising Overview' },
  facebook: { title: 'Facebook Advertising', channel: 'facebook,meta', explain: 'Meta Ad Library rows without a platform are listed here; Instagram-only placements are on the Instagram page.' },
  instagram: { title: 'Instagram Advertising', channel: 'instagram' },
  tiktok: { title: 'TikTok Advertising', channel: 'tiktok,pangle' },
  youtube: { title: 'YouTube Advertising', channel: 'youtube' },
  snapchat: { title: 'Snapchat Advertising', channel: 'snap' },
  linkedin: { title: 'LinkedIn Advertising', channel: 'linkedin' },
  display: { title: 'Display Advertising', channel: 'display,banner,gdn,admob,google display' },
  ctv: { title: 'CTV and OTT Advertising', channel: 'ctv,ott,connected tv,roku,smart tv,fire tv' },
  advertisers: { title: 'Advertiser Rankings' },
  publishers: { title: 'Publisher Rankings (Ads)' },
  spend: { title: 'Advertising Spend' },
  impressions: { title: 'Impression Estimates' },
  mix: { title: 'Advertising Channel Mix' },
  sov: { title: 'Share of Voice (Digital)' },
  creatives: { title: 'Creative Explorer (Digital)' },
  campaigns: { title: 'Campaign History' },
  programmatic: { title: 'Programmatic Advertising', channel: 'applovin,unity,ironsource,levelplay,mintegral,admob,pangle,vungle,liftoff,chartboost,inmobi,digital turbine,fyber,moloco,dv360,display & video,trade desk,bigo,yandex' },
  brands: { title: 'Brand Comparison' },
  'pk-campaigns': { title: 'Successful Advertising Campaigns (Pakistan)' },
};

export const CHANNELS: [string, string][] = [
  ['Facebook', 'facebook,meta'], ['Instagram', 'instagram'], ['TikTok', 'tiktok,pangle'], ['YouTube', 'youtube'],
  ['Snapchat', 'snap'], ['LinkedIn', 'linkedin'], ['Display', 'display,banner,gdn,admob,google display'], ['CTV / OTT', 'ctv,ott,connected tv,roku,smart tv,fire tv'],
];

export const fmtN = (v: any, unit = '', digits = 1) =>
  v == null || v === '' || (typeof v === 'number' && !isFinite(v)) ? '—' : `${Number(v).toLocaleString(undefined, { maximumFractionDigits: digits })}${unit === '%' ? '%' : unit ? ' ' + unit : ''}`;
export const fmtMoney = (m?: Record<string, number | null> | null, digits = 2) =>
  m && Object.keys(m).length ? Object.entries(m).map(([c, v]) => `${c} ${fmtN(v, '', digits)}`).join(' · ') : '—';
