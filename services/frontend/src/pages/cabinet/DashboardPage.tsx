import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  PieChart, Pie, Cell, BarChart, Bar, XAxis, YAxis,
  Tooltip, ResponsiveContainer, Legend,
} from "recharts";
import {
  dashboardApi,
  type NewsStats,
  type CompaniesOverview,
} from "@/api/dashboard";
import Card from "@/components/ui/Card";

// ── Утилиты ─────────────────────────────────────────────────────────────────

const SENTIMENT_COLORS: Record<string, string> = {
  positive: "#22c55e",
  neutral: "#94a3b8",
  negative: "#ef4444",
};
const SENTIMENT_RU: Record<string, string> = {
  positive: "Позитивные",
  neutral: "Нейтральные",
  negative: "Негативные",
};

const RISK_COLORS: Record<string, string> = {
  financial: "#f97316",
  legal: "#a855f7",
  reputational: "#f43f5e",
  operational: "#3b82f6",
};
const RISK_RU: Record<string, string> = {
  financial: "Финансовый",
  legal: "Юридический",
  reputational: "Репутационный",
  operational: "Операционный",
};

function scoreColor(score: number) {
  if (score >= 70) return "text-green-600";
  if (score >= 40) return "text-amber-600";
  return "text-red-600";
}

// ── Загрузка с состоянием ────────────────────────────────────────────────────

function useAsync<T>(fetcher: () => Promise<{ data: T }>) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    fetcher()
      .then((r) => setData(r.data))
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }, []);

  return { data, loading, error };
}

// ── Секция: Статистика новостей ───────────────────────────────────────────────

function StatsSection({ stats }: { stats: NewsStats }) {
  const pieData = stats.sentiment_distribution.map((s) => ({
    name: SENTIMENT_RU[s.label] ?? s.label,
    value: s.count,
    fill: SENTIMENT_COLORS[s.label] ?? "#94a3b8",
  }));

  const barData = stats.risk_categories.map((r) => ({
    name: RISK_RU[r.category] ?? r.category,
    count: r.count,
    fill: RISK_COLORS[r.category] ?? "#94a3b8",
  }));

  return (
    <div className="grid gap-4 lg:grid-cols-3">
      {/* Счётчики */}
      <Card className="flex flex-col gap-4">
        <h2 className="text-base font-semibold text-slate-900">Поток новостей</h2>
        <div className="flex flex-col gap-3">
          {[
            { label: "Сегодня", value: stats.news_today },
            { label: "За 7 дней", value: stats.news_week },
            { label: "За 30 дней", value: stats.news_month },
          ].map(({ label, value }) => (
            <div key={label} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2">
              <span className="text-sm text-slate-600">{label}</span>
              <span className="text-lg font-bold text-slate-900">{value.toLocaleString("ru-RU")}</span>
            </div>
          ))}
        </div>
      </Card>

      {/* Pie chart — тональность */}
      <Card>
        <h2 className="mb-2 text-base font-semibold text-slate-900">Тональность (30 дн.)</h2>
        {pieData.length === 0 ? (
          <p className="py-8 text-center text-sm text-slate-400">Нет данных</p>
        ) : (
          <ResponsiveContainer width="100%" height={180}>
            <PieChart>
              <Pie data={pieData} dataKey="value" cx="50%" cy="50%" outerRadius={70} label={false}>
                {pieData.map((entry, i) => (
                  <Cell key={i} fill={entry.fill} />
                ))}
              </Pie>
              <Tooltip formatter={(v: number, name: string) => [v.toLocaleString("ru-RU"), name]} />
              <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12 }} />
            </PieChart>
          </ResponsiveContainer>
        )}
      </Card>

      {/* Bar chart — категории риска */}
      <Card>
        <h2 className="mb-2 text-base font-semibold text-slate-900">Категории риска (30 дн.)</h2>
        {barData.length === 0 ? (
          <p className="py-8 text-center text-sm text-slate-400">Нет данных</p>
        ) : (
          <ResponsiveContainer width="100%" height={180}>
            <BarChart data={barData} margin={{ left: -20 }}>
              <XAxis dataKey="name" tick={{ fontSize: 10, fill: "#94a3b8" }} />
              <YAxis tick={{ fontSize: 11, fill: "#94a3b8" }} />
              <Tooltip formatter={(v: number) => [v, "Новостей"]} />
              <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                {barData.map((entry, i) => (
                  <Cell key={i} fill={entry.fill} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        )}
      </Card>
    </div>
  );
}

// ── Секция: Компании ─────────────────────────────────────────────────────────

function CompaniesSection({ overview, onNavigate }: { overview: CompaniesOverview; onNavigate: (id: number) => void }) {
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      {/* Топ лучших */}
      <Card>
        <h2 className="mb-3 text-base font-semibold text-slate-900">Топ-5 лучших</h2>
        {overview.top_best.length === 0 ? (
          <p className="text-sm text-slate-400">Нет данных</p>
        ) : (
          <ol className="flex flex-col gap-2">
            {overview.top_best.map((c, i) => (
              <li
                key={c.company_id}
                onClick={() => onNavigate(c.company_id)}
                className="flex cursor-pointer items-center justify-between rounded-lg px-3 py-2 hover:bg-slate-50 transition-colors"
              >
                <div className="flex items-center gap-2 min-w-0">
                  <span className="shrink-0 text-xs font-bold text-slate-400">{i + 1}</span>
                  <span className="truncate text-sm font-medium text-slate-900">{c.name}</span>
                </div>
                <span className={`shrink-0 text-base font-bold ${scoreColor(c.score)}`}>
                  {c.score.toFixed(1)}
                </span>
              </li>
            ))}
          </ol>
        )}
      </Card>

      {/* Топ худших */}
      <Card>
        <h2 className="mb-3 text-base font-semibold text-slate-900">Топ-5 худших</h2>
        {overview.top_worst.length === 0 ? (
          <p className="text-sm text-slate-400">Нет данных</p>
        ) : (
          <ol className="flex flex-col gap-2">
            {overview.top_worst.map((c, i) => (
              <li
                key={c.company_id}
                onClick={() => onNavigate(c.company_id)}
                className="flex cursor-pointer items-center justify-between rounded-lg px-3 py-2 hover:bg-slate-50 transition-colors"
              >
                <div className="flex items-center gap-2 min-w-0">
                  <span className="shrink-0 text-xs font-bold text-slate-400">{i + 1}</span>
                  <span className="truncate text-sm font-medium text-slate-900">{c.name}</span>
                </div>
                <span className={`shrink-0 text-base font-bold ${scoreColor(c.score)}`}>
                  {c.score.toFixed(1)}
                </span>
              </li>
            ))}
          </ol>
        )}
      </Card>

      {/* Падения скора */}
      <Card>
        <h2 className="mb-3 text-base font-semibold text-slate-900">Падения за 24ч</h2>
        {overview.score_drops.length === 0 ? (
          <p className="py-4 text-center text-sm text-slate-400">Резких падений нет 🎉</p>
        ) : (
          <ol className="flex flex-col gap-2">
            {overview.score_drops.map((c) => (
              <li
                key={c.company_id}
                onClick={() => onNavigate(c.company_id)}
                className="flex cursor-pointer items-start justify-between rounded-lg px-3 py-2 hover:bg-red-50 transition-colors"
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-slate-900">{c.name}</p>
                  <p className="text-xs text-slate-400">
                    {c.previous_score.toFixed(1)} → {c.current_score.toFixed(1)}
                  </p>
                </div>
                <span className="shrink-0 text-sm font-bold text-red-600">
                  {c.change.toFixed(1)}
                </span>
              </li>
            ))}
          </ol>
        )}
      </Card>
    </div>
  );
}

// ── Скелетон загрузки ────────────────────────────────────────────────────────

function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`animate-pulse rounded-lg bg-slate-100 ${className}`} />;
}

// ── Основной компонент ───────────────────────────────────────────────────────

export default function DashboardPage() {
  const navigate = useNavigate();
  const stats = useAsync(dashboardApi.getStats);
  const companies = useAsync(dashboardApi.getCompanies);

  return (
    <div className="p-6 lg:p-8">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-slate-900">Дашборд</h1>
        <p className="mt-1 text-sm text-slate-500">Аналитика системы мониторинга</p>
      </div>

      {/* Статистика новостей */}
      <div className="mb-6">
        {stats.loading ? (
          <div className="grid gap-4 lg:grid-cols-3">
            <Skeleton className="h-44" />
            <Skeleton className="h-44" />
            <Skeleton className="h-44" />
          </div>
        ) : stats.error || !stats.data ? (
          <Card><p className="text-sm text-slate-400">Не удалось загрузить статистику</p></Card>
        ) : (
          <StatsSection stats={stats.data} />
        )}
      </div>

      {/* Компании */}
      <div>
        {companies.loading ? (
          <div className="grid gap-4 lg:grid-cols-3">
            <Skeleton className="h-48" />
            <Skeleton className="h-48" />
            <Skeleton className="h-48" />
          </div>
        ) : companies.error || !companies.data ? (
          <Card><p className="text-sm text-slate-400">Не удалось загрузить данные по компаниям</p></Card>
        ) : (
          <CompaniesSection
            overview={companies.data}
            onNavigate={(id) => navigate(`/cabinet/monitoring/${id}`)}
          />
        )}
      </div>
    </div>
  );
}
