import axios from "axios";

const alertingClient = axios.create({
  baseURL: "/alerting/api/v1",
  timeout: 10000,
});

alertingClient.interceptors.request.use((config) => {
  const token = localStorage.getItem("access_token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

export interface Notification {
  id: number;
  company_id: number | null;
  company_name: string | null;
  alert_type: "score_drop" | "negative_spike";
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export const alertingApi = {
  list: () => alertingClient.get<Notification[]>("/notifications"),
  unreadCount: () => alertingClient.get<{ count: number }>("/notifications/unread"),
  markRead: (id: number) => alertingClient.post(`/notifications/${id}/read`),
  markAllRead: () => alertingClient.post("/notifications/read-all"),
};
