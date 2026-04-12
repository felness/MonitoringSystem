import api from "./client";

export interface AlertSettings {
  score_threshold: number;
  negative_spike_factor: number;
  negative_spike_min: number;
  is_enabled: boolean;
}

export const alertSettingsApi = {
  get: () => api.get<AlertSettings>("/alert-settings"),
  update: (data: AlertSettings) => api.put<AlertSettings>("/alert-settings", data),
};
