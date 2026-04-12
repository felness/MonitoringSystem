import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, ReferenceLine,
} from "recharts";
import { monitoringApi, type MonitoringCompanyDetail, type NewsItemSentiment, type ReportResponse, type ScoreHistoryPoint } from "@/api/monitoring";
import Card from "@/components/ui/Card";
import Button from "@/components/ui/Button";

// ── Утилиты ─────────────────────────────────────────────────────────────────

function ScoreGauge({ score }: { score: number | null }) {
  if (score === null) {
    return (
      <div className="flex flex-col items-center gap-1">
        <div className="text-4xl font-bold text-slate-300">—</div>
        <div className="text-sm text-slate-400">Нет данных</div>
      </div>
    );
  }
  const color = score >= 70 ? "text-green-600" : score >= 40 ? "text-amber-600" : "text-red-600";
  const label = score >= 70 ? "Хорошая" : score >= 40 ? "Умеренная" : "Критическая";
  return (
    <div className="flex flex-col items-center gap-1">
      <div className={`text-5xl font-bold ${color}`}>{score.toFixed(1)}</div>
      <div className="text-sm font-medium text-slate-500">{label} репутация</div>
    </div>
  );
}

const LABEL_STYLES: Record<string, string> = {
  positive: "bg-green-100 text-green-700",
  neutral:  "bg-slate-100 text-slate-600",
  negative: "bg-red-100 text-red-700",
};
const LABEL_RU: Record<string, string> = {
  positive: "Позитивная",
  neutral:  "Нейтральная",
  negative: "Негативная",
};

const RISK_STYLES: Record<string, string> = {
  financial:     "bg-orange-100 text-orange-700",
  legal:         "bg-purple-100 text-purple-700",
  reputational:  "bg-rose-100 text-rose-700",
  operational:   "bg-blue-100 text-blue-700",
};
const RISK_RU: Record<string, string> = {
  financial:     "Финансовый",
  legal:         "Юридический",
  reputational:  "Репутационный",
  operational:   "Операционный",
};

function NewsCard({ item }: { item: NewsItemSentiment }) {
  const date = item.published_at
    ? new Date(item.published_at).toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit", year: "numeric" })
    : null;

  return (
    <div className="flex flex-col gap-2 rounded-lg border border-slate-100 p-4 hover:border-slate-200 transition-colors">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          {item.url ? (
            <a href={item.url} target="_blank" rel="noopener noreferrer"
               className="text-sm font-medium text-slate-900 hover:text-brand-600 transition-colors line-clamp-2">
              {item.title || item.url}
            </a>
          ) : (
            <p className="text-sm font-medium text-slate-900 line-clamp-2">{item.title || "Без заголовка"}</p>
          )}
        </div>
        <span className={`shrink-0 rounded-full px-2.5 py-0.5 text-xs font-medium ${LABEL_STYLES[item.label] ?? "bg-slate-100 text-slate-600"}`}>
          {LABEL_RU[item.label] ?? item.label}
        </span>
      </div>

      <div className="flex items-center gap-2 flex-wrap">
        <span className="text-xs text-slate-400">{item.source_name}</span>
        {date && <span className="text-xs text-slate-400">· {date}</span>}
        {item.risk_category && item.risk_category !== "none" && (
          <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${RISK_STYLES[item.risk_category] ?? "bg-slate-100 text-slate-500"}`}>
            {RISK_RU[item.risk_category] ?? item.risk_category}
          </span>
        )}
      </div>
    </div>
  );
}

// ── График истории ───────────────────────────────────────────────────────────

const HISTORY_DAYS_OPTIONS = [7, 14, 30] as const;
type HistoryDays = typeof HISTORY_DAYS_OPTIONS[number];

function ScoreChart({ data }: { data: ScoreHistoryPoint[] }) {
  if (data.length === 0) {
    return (
      <p className="py-8 text-center text-sm text-slate-400">
        История скора появится после накопления данных (обновляется раз в час)
      </p>
    );
  }

  const chartData = data.map((p) => ({
    date: new Date(p.calculated_at).toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit" }),
    score: Number(p.score.toFixed(1)),
  }));

  return (
    <ResponsiveContainer width="100%" height={200}>
      <LineChart data={chartData} margin={{ top: 4, right: 8, left: -16, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
        <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#94a3b8" }} />
        <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#94a3b8" }} />
        <Tooltip
          contentStyle={{ fontSize: 12, borderRadius: 8, border: "1px solid #e2e8f0" }}
          formatter={(value: number) => [`${value}`, "Скор"]}
        />
        <ReferenceLine y={70} stroke="#86efac" strokeDasharray="4 4" />
        <ReferenceLine y={40} stroke="#fca5a5" strokeDasharray="4 4" />
        <Line
          type="monotone"
          dataKey="score"
          stroke="#6366f1"
          strokeWidth={2}
          dot={data.length <= 24}
          activeDot={{ r: 4 }}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}

// ── Фильтры новостей ─────────────────────────────────────────────────────────

type SentimentFilter = "all" | "positive" | "neutral" | "negative";

function NewsFilters({
  news,
  search, onSearch,
  sentiment, onSentiment,
  source, onSource,
}: {
  news: NewsItemSentiment[];
  search: string; onSearch: (v: string) => void;
  sentiment: SentimentFilter; onSentiment: (v: SentimentFilter) => void;
  source: string; onSource: (v: string) => void;
}) {
  const sources = Array.from(new Set(news.map((n) => n.source_name).filter(Boolean)));

  const SENTIMENTS: { value: SentimentFilter; label: string }[] = [
    { value: "all",      label: "Все" },
    { value: "positive", label: "Позитивные" },
    { value: "neutral",  label: "Нейтральные" },
    { value: "negative", label: "Негативные" },
  ];

  return (
    <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:flex-wrap">
      {/* Поиск по тексту */}
      <div className="relative flex-1 min-w-[200px]">
        <svg className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400"
             fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-5.197-5.197m0 0A7.5 7.5 0 105.196 5.196a7.5 7.5 0 0010.607 10.607z" />
        </svg>
        <input
          type="text"
          value={search}
          onChange={(e) => onSearch(e.target.value)}
          placeholder="Поиск по заголовку..."
          className="w-full rounded-lg border border-slate-200 bg-white py-1.5 pl-8 pr-3 text-sm text-slate-900 placeholder-slate-400 focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-100"
        />
        {search && (
          <button onClick={() => onSearch("")}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600">
            <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        )}
      </div>

      {/* Фильтр по тональности */}
      <div className="flex gap-1">
        {SENTIMENTS.map(({ value, label }) => (
          <button
            key={value}
            onClick={() => onSentiment(value)}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
              sentiment === value
                ? value === "positive" ? "bg-green-600 text-white"
                  : value === "negative" ? "bg-red-600 text-white"
                  : value === "neutral" ? "bg-slate-600 text-white"
                  : "bg-indigo-600 text-white"
                : "bg-slate-100 text-slate-600 hover:bg-slate-200"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Фильтр по источнику */}
      {sources.length > 1 && (
        <select
          value={source}
          onChange={(e) => onSource(e.target.value)}
          className="rounded-lg border border-slate-200 bg-white py-1.5 pl-3 pr-7 text-xs text-slate-700 focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-100"
        >
          <option value="all">Все источники</option>
          {sources.map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
      )}
    </div>
  );
}

// ── Основной компонент ───────────────────────────────────────────────────────

export default function MonitoringDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const companyId = Number(id);

  const [data, setData] = useState<MonitoringCompanyDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [history, setHistory] = useState<ScoreHistoryPoint[]>([]);
  const [historyDays, setHistoryDays] = useState<HistoryDays>(30);
  const [historyLoading, setHistoryLoading] = useState(false);

  const [reportLoading, setReportLoading] = useState(false);
  const [report, setReport] = useState<ReportResponse | null>(null);
  const [reportError, setReportError] = useState<string | null>(null);
  const [pdfLoading, setPdfLoading] = useState(false);

  const [newsSearch, setNewsSearch] = useState("");
  const [newsSentiment, setNewsSentiment] = useState<SentimentFilter>("all");
  const [newsSource, setNewsSource] = useState("all");

  useEffect(() => {
    if (!companyId) return;
    monitoringApi.getDetail(companyId)
      .then((r) => setData(r.data))
      .catch(() => setError("Не удалось загрузить данные компании"))
      .finally(() => setLoading(false));
  }, [companyId]);

  useEffect(() => {
    if (!companyId) return;
    setHistoryLoading(true);
    monitoringApi.getHistory(companyId, historyDays)
      .then((r) => setHistory(r.data))
      .catch(() => setHistory([]))
      .finally(() => setHistoryLoading(false));
  }, [companyId, historyDays]);

  const handleGenerateReport = async () => {
    setReportLoading(true);
    setReportError(null);
    try {
      const r = await monitoringApi.generateReport(companyId, 7);
      setReport(r.data);
    } catch (e: any) {
      setReportError(e.response?.data?.detail || "Ошибка генерации отчёта");
    }
    setReportLoading(false);
  };

  const handleExportPdf = async () => {
    setPdfLoading(true);
    setReportError(null);
    try {
      const res = await monitoringApi.exportPdf(companyId, 7);
      const blob = new Blob([res.data], { type: "application/pdf" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `report_${data?.name || companyId}_${new Date().toISOString().slice(0, 10)}.pdf`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (e: any) {
      setReportError(e.response?.data?.detail || "Ошибка генерации PDF");
    }
    setPdfLoading(false);
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-32">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-brand-200 border-t-brand-600" />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="p-6 lg:p-8">
        <p className="text-sm text-red-600">{error || "Компания не найдена"}</p>
        <Button variant="outline" className="mt-4" onClick={() => navigate("/cabinet/monitoring")}>
          ← Назад
        </Button>
      </div>
    );
  }

  const { sentiment } = data;
  const total = sentiment.news_count;

  const filteredNews = data.recent_news.filter((item) => {
    if (newsSentiment !== "all" && item.label !== newsSentiment) return false;
    if (newsSource !== "all" && item.source_name !== newsSource) return false;
    if (newsSearch) {
      const q = newsSearch.toLowerCase();
      const title = (item.title || item.url || "").toLowerCase();
      if (!title.includes(q)) return false;
    }
    return true;
  });

  return (
    <div className="p-6 lg:p-8">
      {/* Шапка */}
      <div className="mb-6 flex items-center gap-4">
        <button
          onClick={() => navigate("/cabinet/monitoring")}
          className="flex items-center gap-1.5 text-sm text-slate-500 hover:text-slate-900 transition-colors"
        >
          <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M15.75 19.5L8.25 12l7.5-7.5" />
          </svg>
          Мониторинг
        </button>
      </div>

      <div className="mb-6">
        <h1 className="text-2xl font-bold text-slate-900">{data.name}</h1>
        <p className="mt-0.5 text-sm text-slate-400">ИНН: {data.inn}</p>
      </div>

      {/* Скор + статистика */}
      <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="flex flex-col items-center justify-center py-6 sm:col-span-2 lg:col-span-1">
          <p className="mb-3 text-xs font-medium uppercase tracking-wide text-slate-400">Репутационный скор</p>
          <ScoreGauge score={sentiment.score} />
          {sentiment.calculated_at && (
            <p className="mt-2 text-xs text-slate-400">
              обновлён {new Date(sentiment.calculated_at).toLocaleDateString("ru-RU")}
            </p>
          )}
        </Card>

        <Card className="flex flex-col items-center justify-center py-6">
          <p className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-400">Позитивных</p>
          <p className="text-3xl font-bold text-green-600">{sentiment.positive_count}</p>
          {total > 0 && <p className="mt-1 text-xs text-slate-400">{Math.round(sentiment.positive_count / total * 100)}%</p>}
        </Card>

        <Card className="flex flex-col items-center justify-center py-6">
          <p className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-400">Нейтральных</p>
          <p className="text-3xl font-bold text-slate-500">{sentiment.neutral_count}</p>
          {total > 0 && <p className="mt-1 text-xs text-slate-400">{Math.round(sentiment.neutral_count / total * 100)}%</p>}
        </Card>

        <Card className="flex flex-col items-center justify-center py-6">
          <p className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-400">Негативных</p>
          <p className="text-3xl font-bold text-red-600">{sentiment.negative_count}</p>
          {total > 0 && <p className="mt-1 text-xs text-slate-400">{Math.round(sentiment.negative_count / total * 100)}%</p>}
        </Card>
      </div>

      {/* График истории скора */}
      <Card className="mb-6">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-900">История репутационного скора</h2>
          <div className="flex gap-1">
            {HISTORY_DAYS_OPTIONS.map((d) => (
              <button
                key={d}
                onClick={() => setHistoryDays(d)}
                className={`rounded px-2.5 py-1 text-xs font-medium transition-colors ${
                  historyDays === d
                    ? "bg-indigo-600 text-white"
                    : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                }`}
              >
                {d} дн.
              </button>
            ))}
          </div>
        </div>
        {historyLoading ? (
          <div className="flex h-[200px] items-center justify-center">
            <div className="h-6 w-6 animate-spin rounded-full border-4 border-indigo-200 border-t-indigo-600" />
          </div>
        ) : (
          <ScoreChart data={history} />
        )}
        <p className="mt-2 text-xs text-slate-400">
          Пунктирные линии: зелёная — порог хорошей репутации (70), красная — порог критической (40)
        </p>
      </Card>

      {/* Генерация отчёта */}
      <Card className="mb-6">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Аналитическое резюме</h2>
            <p className="text-sm text-slate-500">Краткий отчёт на основе новостей за последние 7 дней</p>
          </div>
          <div className="flex gap-2">
            <Button onClick={handleGenerateReport} loading={reportLoading} disabled={reportLoading}>
              Сгенерировать
            </Button>
            <Button variant="outline" onClick={handleExportPdf} loading={pdfLoading} disabled={pdfLoading}>
              Скачать PDF
            </Button>
          </div>
        </div>

        {reportError && (
          <p className="mt-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{reportError}</p>
        )}

        {report && (
          <div className="mt-4 rounded-lg bg-slate-50 px-4 py-4">
            <p className="text-sm leading-relaxed text-slate-700 whitespace-pre-wrap">{report.summary}</p>
            <p className="mt-3 text-xs text-slate-400">
              Сгенерировано {new Date(report.generated_at).toLocaleString("ru-RU")}
            </p>
          </div>
        )}
      </Card>

      {/* Последние новости */}
      <Card>
        <div className="mb-4 flex items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-slate-900">
            Последние новости
            {data.recent_news.length > 0 && (
              <span className="ml-2 text-sm font-normal text-slate-400">
                {filteredNews.length !== data.recent_news.length
                  ? `${filteredNews.length} из ${data.recent_news.length}`
                  : data.recent_news.length}
              </span>
            )}
          </h2>
        </div>

        {data.recent_news.length === 0 ? (
          <p className="py-8 text-center text-sm text-slate-400">
            Нет обработанных новостей за последние 30 дней
          </p>
        ) : (
          <>
            <NewsFilters
              news={data.recent_news}
              search={newsSearch} onSearch={setNewsSearch}
              sentiment={newsSentiment} onSentiment={setNewsSentiment}
              source={newsSource} onSource={setNewsSource}
            />
            {filteredNews.length === 0 ? (
              <p className="py-8 text-center text-sm text-slate-400">
                Нет новостей по выбранным фильтрам
              </p>
            ) : (
              <div className="flex flex-col gap-3">
                {filteredNews.map((item) => (
                  <NewsCard key={item.news_item_id} item={item} />
                ))}
              </div>
            )}
          </>
        )}
      </Card>
    </div>
  );
}
