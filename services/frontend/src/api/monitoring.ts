import api from "./client";

export interface SentimentStats {
  score: number | null;
  positive_count: number;
  negative_count: number;
  neutral_count: number;
  news_count: number;
  calculated_at: string | null;
}

export interface MonitoringCompany {
  company_id: number;
  inn: string;
  name: string;
  sentiment: SentimentStats;
}

export interface NewsItemSentiment {
  news_item_id: number;
  title: string | null;
  url: string | null;
  published_at: string | null;
  source_name: string;
  source_type: string;
  label: "positive" | "negative" | "neutral";
  confidence: number;
  risk_category: string | null;
  analyzed_text: string | null;
}

export interface MonitoringCompanyDetail {
  company_id: number;
  inn: string;
  name: string;
  sentiment: SentimentStats;
  recent_news: NewsItemSentiment[];
}

export interface ReportResponse {
  company_id: number;
  company_name: string;
  summary: string;
  generated_at: string;
}

export interface ScoreHistoryPoint {
  calculated_at: string;
  score: number;
  positive_count: number;
  negative_count: number;
  neutral_count: number;
  news_count: number;
}

export const monitoringApi = {
  list: () => api.get<MonitoringCompany[]>("/monitoring"),
  getDetail: (id: number) => api.get<MonitoringCompanyDetail>(`/monitoring/${id}`),
  getHistory: (id: number, days = 30) =>
    api.get<ScoreHistoryPoint[]>(`/monitoring/${id}/history`, { params: { days } }),
  generateReport: (id: number, windowDays = 7) =>
    api.post<ReportResponse>(`/monitoring/${id}/report`, { window_days: windowDays }),
  exportPdf: (id: number, windowDays = 7) =>
    api.post(`/monitoring/${id}/report/pdf`, { window_days: windowDays }, { responseType: "blob" }),
};
