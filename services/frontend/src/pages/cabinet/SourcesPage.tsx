import { useEffect, useState } from "react";
import { dashboardApi, type SourceStat } from "@/api/dashboard";
import Card from "@/components/ui/Card";

const SOURCE_TYPE_LABEL: Record<string, string> = {
  rss: "RSS",
  html: "HTML",
  telegram: "Telegram",
};

const SOURCE_TYPE_COLOR: Record<string, string> = {
  rss: "bg-blue-100 text-blue-700",
  html: "bg-violet-100 text-violet-700",
  telegram: "bg-sky-100 text-sky-700",
};

export default function SourcesPage() {
  const [sources, setSources] = useState<SourceStat[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    dashboardApi.getSources()
      .then((r) => setSources(r.data))
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="p-6 lg:p-8">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-slate-900">Источники</h1>
        <p className="mt-1 text-sm text-slate-500">Активные источники новостей в системе</p>
      </div>

      <Card>
        {loading ? (
          <div className="flex items-center justify-center py-16">
            <div className="h-8 w-8 animate-spin rounded-full border-4 border-brand-200 border-t-brand-600" />
          </div>
        ) : error ? (
          <p className="py-8 text-center text-sm text-slate-400">Не удалось загрузить источники</p>
        ) : sources.length === 0 ? (
          <p className="py-8 text-center text-sm text-slate-400">Источники не найдены</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-100 text-left text-xs font-medium uppercase tracking-wide text-slate-400">
                  <th className="pb-3 pr-4">Источник</th>
                  <th className="pb-3 pr-4">Тип</th>
                  <th className="pb-3 pr-4">Последний сбор</th>
                  <th className="pb-3 text-right">Новостей (30 дн.)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {sources.map((s) => (
                  <tr key={s.id} className="hover:bg-slate-50 transition-colors">
                    <td className="py-3 pr-4">
                      <span className="font-medium text-slate-900">{s.name}</span>
                      {s.base_url && (
                        <a
                          href={s.base_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="ml-2 text-xs text-slate-400 hover:text-brand-600"
                        >
                          ↗
                        </a>
                      )}
                    </td>
                    <td className="py-3 pr-4">
                      <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${SOURCE_TYPE_COLOR[s.type] ?? "bg-slate-100 text-slate-600"}`}>
                        {SOURCE_TYPE_LABEL[s.type] ?? s.type}
                      </span>
                    </td>
                    <td className="py-3 pr-4 text-slate-500">
                      {s.last_fetched_at
                        ? new Date(s.last_fetched_at).toLocaleString("ru-RU", {
                            day: "2-digit", month: "2-digit",
                            hour: "2-digit", minute: "2-digit",
                          })
                        : "—"}
                    </td>
                    <td className="py-3 text-right font-semibold text-slate-900">
                      {s.news_count_30d.toLocaleString("ru-RU")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
