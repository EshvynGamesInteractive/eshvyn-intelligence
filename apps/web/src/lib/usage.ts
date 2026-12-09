export const usageViews: Record<string, string> = {
  overview: 'Usage Overview', dau: 'Daily Active Users', wau: 'Weekly Active Users', mau: 'Monthly Active Users',
  stickiness: 'DAU/MAU Ratio', growth: 'Active User Growth', sessions: 'Session Count', duration: 'Session Duration',
  frequency: 'Session Frequency', time: 'Time Spent', d1: 'D1 Retention', d7: 'D7 Retention', d14: 'D14 Retention',
  d30: 'D30 Retention', churn: 'Churn Rate', 'install-base': 'Install Base', penetration: 'Market Penetration',
  overlap: 'Audience Overlap', geography: 'Geographic Usage', metro: 'Metro Usage', benchmark: 'Engagement Benchmarking',
};

/** Time-series pages: which daily field to chart, how to show it and what it means. */
export const seriesViews: Record<string, { key: string; label: string; unit?: string; avgKey?: string; explain: string }> = {
  dau: { key: 'dau', label: 'Daily active users', avgKey: 'avg_dau', explain: 'Unique users who opened the game each day.' },
  wau: { key: 'wau', label: 'Weekly active users', avgKey: 'latest_wau', explain: 'Unique users in the trailing 7 days, as reported by your analytics. WAU cannot be added up from DAU, so it only appears where your tool reported it.' },
  mau: { key: 'mau', label: 'Monthly active users', avgKey: 'latest_mau', explain: 'Unique users in the trailing 28–30 days, as reported by your analytics.' },
  stickiness: { key: 'dau_mau', label: 'DAU/MAU', unit: '%', avgKey: 'dau_mau', explain: 'Stickiness: the share of monthly users who play on a given day. Higher means players come back more often.' },
  sessions: { key: 'sessions', label: 'Sessions per day', avgKey: 'avg_sessions_per_day', explain: 'Total game sessions started each day.' },
  duration: { key: 'session_minutes', label: 'Avg session length', unit: 'min', avgKey: 'session_minutes', explain: 'Total play time ÷ sessions.' },
  frequency: { key: 'sessions_per_user', label: 'Sessions per active user', avgKey: 'sessions_per_user', explain: 'Sessions ÷ DAU: how many times an average active player opens the game per day.' },
  time: { key: 'minutes_per_user', label: 'Minutes per active user', unit: 'min', avgKey: 'minutes_per_user', explain: 'Total play time ÷ DAU: daily time spent by an average active player.' },
  d1: { key: 'ret_d1', label: 'D1 retention', unit: '%', avgKey: 'ret_d1', explain: '% of each day’s new users who came back the next day. The average is weighted by new users. The latest day stays blank: those players have not reached day 1 yet, so a 0% from your analytics would not be real.' },
  d7: { key: 'ret_d7', label: 'D7 retention', unit: '%', avgKey: 'ret_d7', explain: '% of each day’s new users who came back on day 7. The average is weighted by new users. The last 7 days stay blank: those players have not reached day 7 yet, so a 0% from your analytics would not be real.' },
  d14: { key: 'ret_d14', label: 'D14 retention', unit: '%', avgKey: 'ret_d14', explain: '% of each day’s new users who came back on day 14. The average is weighted by new users. The last 14 days stay blank: those players have not reached day 14 yet, so a 0% from your analytics would not be real.' },
  d30: { key: 'ret_d30', label: 'D30 retention', unit: '%', avgKey: 'ret_d30', explain: '% of each day’s new users who came back on day 30. The average is weighted by new users. The last 30 days stay blank: those players have not reached day 30 yet, so a 0% from your analytics would not be real.' },
  churn: { key: 'churn_d30', label: '30-day churn', unit: '%', avgKey: 'churn_d30', explain: 'New users who did not return on day 30 (100% − D30 retention).' },
};
