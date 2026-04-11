import { useEffect, useState } from "react";
import { useAuthStore } from "@/store/authStore";
import { companiesApi } from "@/api/companies";
import Card from "@/components/ui/Card";

export default function CabinetPage() {
  const { user } = useAuthStore();
  const [companyCount, setCompanyCount] = useState<number | null>(null);

  useEffect(() => {
    companiesApi.list()
      .then((r) => setCompanyCount(r.data.length))
      .catch(() => {});
  }, []);

  const isIndividual = user?.account_type === "individual";

  return (
    <div className="p-6 lg:p-8">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
          Добро пожаловать{isIndividual && user?.first_name ? `, ${user.first_name}` : ""}!
        </h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">Обзор вашего аккаунта и мониторинга</p>
      </div>

      <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          title="Компании на мониторинге"
          value={companyCount === null ? "..." : String(companyCount)}
          subtitle={companyCount === 0 ? "Добавьте первую компанию" : companyCount === 1 ? "1 компания" : `${companyCount} компании`}
          icon={
            <svg className="h-6 w-6 text-brand-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M3.75 21h16.5M4.5 3h15M5.25 3v18m13.5-18v18M9 6.75h1.5m-1.5 3h1.5m-1.5 3h1.5m3-6H15m-1.5 3H15m-1.5 3H15M9 21v-3.375c0-.621.504-1.125 1.125-1.125h3.75c.621 0 1.125.504 1.125 1.125V21" />
            </svg>
          }
        />
        <StatCard
          title="Тип аккаунта"
          value={isIndividual ? "Физическое лицо" : "Юридическое лицо"}
          icon={
            <svg className="h-6 w-6 text-brand-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M15.75 6a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0zM4.501 20.118a7.5 7.5 0 0114.998 0A17.933 17.933 0 0112 21.75c-2.676 0-5.216-.584-7.499-1.632z" />
            </svg>
          }
        />
        <StatCard
          title="Email"
          value={user?.email || "—"}
          icon={
            <svg className="h-6 w-6 text-brand-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M21.75 6.75v10.5a2.25 2.25 0 01-2.25 2.25h-15a2.25 2.25 0 01-2.25-2.25V6.75m19.5 0A2.25 2.25 0 0019.5 4.5h-15a2.25 2.25 0 00-2.25 2.25m19.5 0v.243a2.25 2.25 0 01-1.07 1.916l-7.5 4.615a2.25 2.25 0 01-2.36 0L3.32 8.91a2.25 2.25 0 01-1.07-1.916V6.75" />
            </svg>
          }
        />
        <StatCard
          title="Дата регистрации"
          value={user?.created_at ? new Date(user.created_at).toLocaleDateString("ru-RU") : "—"}
          icon={
            <svg className="h-6 w-6 text-brand-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M6.75 3v2.25M17.25 3v2.25M3 18.75V7.5a2.25 2.25 0 012.25-2.25h13.5A2.25 2.25 0 0121 7.5v11.25m-18 0A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75m-18 0v-7.5A2.25 2.25 0 015.25 9h13.5A2.25 2.25 0 0121 11.25v7.5" />
            </svg>
          }
        />
      </div>

      {!isIndividual && user?.company_name && (
        <Card className="mt-6">
          <h2 className="mb-4 text-lg font-semibold text-slate-900">Данные организации</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <InfoRow label="Название" value={user.company_name} />
            <InfoRow label="ИНН" value={user.inn} />
            <InfoRow label="ОГРН" value={user.ogrn} />
            <InfoRow label="КПП" value={user.kpp} />
            <InfoRow label="Юридический адрес" value={user.legal_address} />
            <InfoRow label="Контактное лицо" value={user.contact_person} />
            <InfoRow label="Должность" value={user.position} />
            <InfoRow label="Телефон" value={user.phone} />
          </div>
        </Card>
      )}
    </div>
  );
}

function StatCard({
  title,
  value,
  subtitle,
  subtitleColor,
  icon,
}: {
  title: string;
  value: string;
  subtitle?: string;
  subtitleColor?: string;
  icon: React.ReactNode;
}) {
  return (
    <Card>
      <div className="flex items-start justify-between">
        <div>
          <p className="text-sm font-medium text-slate-500 dark:text-slate-400">{title}</p>
          <p className="mt-1 text-lg font-semibold text-slate-900 dark:text-white">{value}</p>
          {subtitle && (
            <p className={`mt-0.5 text-xs font-medium ${subtitleColor || "text-slate-500 dark:text-slate-400"}`}>
              {subtitle}
            </p>
          )}
        </div>
        <div className="rounded-lg bg-brand-50 dark:bg-brand-900/30 p-2.5">{icon}</div>
      </div>
    </Card>
  );
}

function InfoRow({ label, value }: { label: string; value: string | null }) {
  return (
    <div>
      <dt className="text-xs font-medium text-slate-500">{label}</dt>
      <dd className="mt-0.5 text-sm text-slate-900">{value || "—"}</dd>
    </div>
  );
}
