import axios from "axios";

const dashboardClient = axios.create({
  baseURL: "/dashboard/api/v1",
  timeout: 15000,
});

dashboardClient.interceptors.request.use((config) => {
  const token = localStorage.getItem("access_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export interface SourceStat {
  id: number;
  name: string;
  type: string;
  base_url: string | null;
  is_active: boolean;
  last_fetched_at: string | null;
  news_count_30d: number;
}

export interface SentimentCount {
  label: string;
  count: number;
}

export interface RiskCount {
  category: string;
  count: number;
}

export interface NewsStats {
  news_today: number;
  news_week: number;
  news_month: number;
  sentiment_distribution: SentimentCount[];
  risk_categories: RiskCount[];
}

export interface CompanyScore {
  company_id: number;
  name: string;
  inn: string;
  score: number;
}

export interface ScoreDrop {
  company_id: number;
  name: string;
  inn: string;
  current_score: number;
  previous_score: number;
  change: number;
}

export interface CompaniesOverview {
  top_best: CompanyScore[];
  top_worst: CompanyScore[];
  score_drops: ScoreDrop[];
}

export const dashboardApi = {
  getSources: () => dashboardClient.get<SourceStat[]>("/sources"),
  getStats: () => dashboardClient.get<NewsStats>("/stats"),
  getCompanies: () => dashboardClient.get<CompaniesOverview>("/companies"),
};
