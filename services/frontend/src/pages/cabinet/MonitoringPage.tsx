import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { monitoringApi, type MonitoringCompany } from "@/api/monitoring";
import Card from "@/components/ui/Card";
import Button from "@/components/ui/Button";

function ScoreBadge({ score }: { score: number | null }) {
  if (score === null) {
    return (
      <span className="inline-flex items-center rounded-full bg-slate-100 px-3 py-1 text-sm font-medium text-slate-500">
        Нет данных
      </span>
    );
  }
  const color =
    score >= 70 ? "bg-green-100 text-green-700"
    : score >= 40 ? "bg-amber-100 text-amber-700"
    : "bg-red-100 text-red-700";
  return (
    <span className={`inline-flex items-center rounded-full px-3 py-1 text-sm font-bold ${color}`}>
      {score.toFixed(1)}
    </span>
  );
}

function SentimentBar({ positive, negative, neutral, total }: {
  positive: number; negative: number; neutral: number; total: number;
}) {
  if (total === 0) return <p className="text-xs text-slate-400">Нет новостей</p>;
  const pct = (n: number) => Math.round((n / total) * 100);
  return (
    <div className="space-y-1">
      <div className="flex h-2 overflow-hidden rounded-full bg-slate-100">
        {positive > 0 && <div className="bg-green-400" style={{ width: `${pct(positive)}%` }} />}
        {neutral > 0  && <div className="bg-slate-300" style={{ width: `${pct(neutral)}%` }} />}
        {negative > 0 && <div className="bg-red-400"   style={{ width: `${pct(negative)}%` }} />}
      </div>
      <div className="flex gap-3 text-xs text-slate-500">
        <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-green-400" />{positive} позит.</span>
        <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-slate-300" />{neutral} нейтр.</span>
        <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-red-400"   />{negative} негат.</span>
      </div>
    </div>
  );
}

export default function MonitoringPage() {
  const [companies, setCompanies] = useState<MonitoringCompany[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const navigate = useNavigate();

  useEffect(() => {
    monitoringApi.list()
      .then((r) => setCompanies(r.data))
      .catch(() => setError("Не удалось загрузить данные мониторинга"))
      .finally(() => setLoading(false));
  }, []);

  const filtered = companies.filter((c) => {
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    return c.name.toLowerCase().includes(q) || c.inn.includes(q);
  });

  return (
    <div className="p-6 lg:p-8">
      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Мониторинг</h1>
          <p className="mt-1 text-sm text-slate-500">
            Репутационный скор и тональность упоминаний по вашим компаниям
          </p>
        </div>
        {companies.length > 1 && (
          <div className="relative w-full sm:w-64">
            <svg className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400"
                 fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-5.197-5.197m0 0A7.5 7.5 0 105.196 5.196a7.5 7.5 0 0010.607 10.607z" />
            </svg>
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Поиск по названию или ИНН..."
              className="w-full rounded-lg border border-slate-200 bg-white py-2 pl-8 pr-8 text-sm text-slate-900 placeholder-slate-400 focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-100"
            />
            {search && (
              <button onClick={() => setSearch("")}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600">
                <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            )}
          </div>
        )}
      </div>

      {loading ? (
        <div className="flex items-center justify-center py-20">
          <div className="h-8 w-8 animate-spin rounded-full border-4 border-brand-200 border-t-brand-600" />
        </div>
      ) : error ? (
        <Card className="py-12 text-center">
          <p className="text-sm text-red-600">{error}</p>
        </Card>
      ) : companies.length === 0 ? (
        <Card className="py-16 text-center">
          <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-brand-50">
            <svg className="h-8 w-8 text-brand-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M3 13.125C3 12.504 3.504 12 4.125 12h2.25c.621 0 1.125.504 1.125 1.125v6.75C7.5 20.496 6.996 21 6.375 21h-2.25A1.125 1.125 0 013 19.875v-6.75zM9.75 8.625c0-.621.504-1.125 1.125-1.125h2.25c.621 0 1.125.504 1.125 1.125v11.25c0 .621-.504 1.125-1.125 1.125h-2.25a1.125 1.125 0 01-1.125-1.125V8.625zM16.5 4.125c0-.621.504-1.125 1.125-1.125h2.25C20.496 3 21 3.504 21 4.125v15.75c0 .621-.504 1.125-1.125 1.125h-2.25a1.125 1.125 0 01-1.125-1.125V4.125z" />
            </svg>
          </div>
          <h3 className="text-base font-semibold text-slate-900">Нет данных для мониторинга</h3>
          <p className="mt-1.5 text-sm text-slate-500">
            Добавьте компании и дождитесь обработки новостей
          </p>
          <Button className="mt-5" onClick={() => navigate("/cabinet/companies")}>
            Перейти к компаниям
          </Button>
        </Card>
      ) : filtered.length === 0 ? (
        <Card className="py-12 text-center">
          <p className="text-sm text-slate-500">
            Нет компаний по запросу{" "}
            <span className="font-medium text-slate-700">«{search}»</span>
          </p>
          <button onClick={() => setSearch("")} className="mt-2 text-xs text-indigo-600 hover:underline">
            Сбросить поиск
          </button>
        </Card>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {filtered.map((c) => (
            <Card key={c.company_id} className="flex flex-col gap-4">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <h3 className="truncate font-semibold text-slate-900">{c.name}</h3>
                  <p className="text-xs text-slate-400">ИНН: {c.inn}</p>
                </div>
                <ScoreBadge score={c.sentiment.score} />
              </div>

              <SentimentBar
                positive={c.sentiment.positive_count}
                negative={c.sentiment.negative_count}
                neutral={c.sentiment.neutral_count}
                total={c.sentiment.news_count}
              />

              <div className="flex items-center justify-between border-t border-slate-100 pt-3">
                <span className="text-xs text-slate-400">
                  {c.sentiment.news_count > 0
                    ? `${c.sentiment.news_count} новостей за 30 дней`
                    : "Нет обработанных новостей"}
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => navigate(`/cabinet/monitoring/${c.company_id}`)}
                >
                  Подробнее
                </Button>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
