import { useAuthStore } from "@/store/authStore";
import Card from "@/components/ui/Card";
import Alert from "@/components/ui/Alert";
import { authApi } from "@/api/auth";
import { useState } from "react";

export default function CabinetPage() {
  const { user, fetchUser } = useAuthStore();
  const [resending, setResending] = useState(false);
  const [resendMsg, setResendMsg] = useState<string | null>(null);

  const handleResend = async () => {
    setResending(true);
    try {
      const res = await authApi.resendVerification();
      setResendMsg(res.data.message);
    } catch {
      setResendMsg("Не удалось отправить письмо");
    }
    setResending(false);
  };

  const isIndividual = user?.account_type === "individual";

  return (
    <div className="p-6 lg:p-8">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-slate-900">
          Добро пожаловать{isIndividual && user?.first_name ? `, ${user.first_name}` : ""}!
        </h1>
        <p className="mt-1 text-sm text-slate-500">Обзор вашего аккаунта и мониторинга</p>
      </div>

      {user && !user.is_email_verified && (
        <Alert variant="warning" className="mb-6">
          <div className="flex items-center justify-between">
            <span>
              Ваш email ещё не подтверждён. Проверьте почту <b>{user.email}</b>.
            </span>
            <button
              onClick={handleResend}
              disabled={resending}
              className="ml-4 shrink-0 text-sm font-medium text-amber-800 underline hover:no-underline disabled:opacity-50"
            >
              {resending ? "Отправка..." : "Отправить повторно"}
            </button>
          </div>
          {resendMsg && <p className="mt-2 text-xs">{resendMsg}</p>}
        </Alert>
      )}

      <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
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
          subtitle={user?.is_email_verified ? "Подтверждён" : "Не подтверждён"}
          subtitleColor={user?.is_email_verified ? "text-green-600" : "text-amber-600"}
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
          <p className="text-sm font-medium text-slate-500">{title}</p>
          <p className="mt-1 text-lg font-semibold text-slate-900">{value}</p>
          {subtitle && (
            <p className={`mt-0.5 text-xs font-medium ${subtitleColor || "text-slate-500"}`}>
              {subtitle}
            </p>
          )}
        </div>
        <div className="rounded-lg bg-brand-50 p-2.5">{icon}</div>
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
