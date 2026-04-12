import { FormEvent, useEffect, useState } from "react";
import { useAuthStore } from "@/store/authStore";
import { authApi } from "@/api/auth";
import { alertSettingsApi, type AlertSettings } from "@/api/alertSettings";
import Button from "@/components/ui/Button";
import Input from "@/components/ui/Input";
import Card from "@/components/ui/Card";
import Alert from "@/components/ui/Alert";
import type { UpdateProfileData } from "@/types";

export default function ProfilePage() {
  const { user, fetchUser } = useAuthStore();
  const isIndividual = user?.account_type === "individual";

  const [saving, setSaving] = useState(false);
  const [success, setSuccess] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [patronymic, setPatronymic] = useState("");
  const [phone, setPhone] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [inn, setInn] = useState("");
  const [ogrn, setOgrn] = useState("");
  const [kpp, setKpp] = useState("");
  const [legalAddress, setLegalAddress] = useState("");
  const [contactPerson, setContactPerson] = useState("");
  const [position, setPosition] = useState("");

  useEffect(() => {
    if (!user) return;
    setFirstName(user.first_name || "");
    setLastName(user.last_name || "");
    setPatronymic(user.patronymic || "");
    setPhone(user.phone || "");
    setCompanyName(user.company_name || "");
    setInn(user.inn || "");
    setOgrn(user.ogrn || "");
    setKpp(user.kpp || "");
    setLegalAddress(user.legal_address || "");
    setContactPerson(user.contact_person || "");
    setPosition(user.position || "");
  }, [user]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSuccess(false);

    const data: UpdateProfileData = isIndividual
      ? { first_name: firstName, last_name: lastName, patronymic, phone }
      : { company_name: companyName, inn, ogrn, kpp, legal_address: legalAddress, contact_person: contactPerson, position, phone };

    try {
      await authApi.updateProfile(data);
      await fetchUser();
      setSuccess(true);
    } catch (err: any) {
      setError(err.response?.data?.detail || "Ошибка при сохранении");
    }
    setSaving(false);
  };

  return (
    <div className="p-6 lg:p-8">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-slate-900">Профиль</h1>
        <p className="mt-1 text-sm text-slate-500">Управление персональными данными</p>
      </div>

      <Card className="max-w-2xl">
        {success && (
          <Alert variant="success" onClose={() => setSuccess(false)} className="mb-4">
            Данные успешно сохранены
          </Alert>
        )}
        {error && (
          <Alert variant="error" onClose={() => setError(null)} className="mb-4">
            {error}
          </Alert>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="rounded-lg bg-slate-50 px-4 py-3">
            <p className="text-xs font-medium text-slate-500">Email</p>
            <p className="text-sm font-medium text-slate-900">{user?.email}</p>
          </div>

          <div className="rounded-lg bg-slate-50 px-4 py-3">
            <p className="text-xs font-medium text-slate-500">Тип аккаунта</p>
            <p className="text-sm font-medium text-slate-900">
              {isIndividual ? "Физическое лицо" : "Юридическое лицо"}
            </p>
          </div>

          <hr className="border-slate-200" />

          {isIndividual ? (
            <>
              <div className="grid grid-cols-2 gap-3">
                <Input label="Фамилия" value={lastName} onChange={(e) => setLastName(e.target.value)} />
                <Input label="Имя" value={firstName} onChange={(e) => setFirstName(e.target.value)} />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <Input label="Отчество" value={patronymic} onChange={(e) => setPatronymic(e.target.value)} />
                <Input label="Телефон" type="tel" value={phone} onChange={(e) => setPhone(e.target.value)} />
              </div>
            </>
          ) : (
            <>
              <Input label="Название организации" value={companyName} onChange={(e) => setCompanyName(e.target.value)} />
              <div className="grid grid-cols-3 gap-3">
                <Input label="ИНН" value={inn} onChange={(e) => setInn(e.target.value)} />
                <Input label="ОГРН" value={ogrn} onChange={(e) => setOgrn(e.target.value)} />
                <Input label="КПП" value={kpp} onChange={(e) => setKpp(e.target.value)} />
              </div>
              <Input label="Юридический адрес" value={legalAddress} onChange={(e) => setLegalAddress(e.target.value)} />
              <div className="grid grid-cols-2 gap-3">
                <Input label="Контактное лицо" value={contactPerson} onChange={(e) => setContactPerson(e.target.value)} />
                <Input label="Должность" value={position} onChange={(e) => setPosition(e.target.value)} />
              </div>
              <Input label="Телефон" type="tel" value={phone} onChange={(e) => setPhone(e.target.value)} />
            </>
          )}

          <div className="flex justify-end pt-2">
            <Button type="submit" loading={saving}>
              Сохранить изменения
            </Button>
          </div>
        </form>
      </Card>

      <AlertSettingsCard />
    </div>
  );
}

function AlertSettingsCard() {
  const [settings, setSettings] = useState<AlertSettings>({
    score_threshold: 40,
    negative_spike_factor: 2.0,
    negative_spike_min: 3,
    is_enabled: true,
  });
  const [draft, setDraft] = useState<AlertSettings>(settings);
  const [editing, setEditing] = useState(false);
  const [hasSaved, setHasSaved] = useState(false);
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    alertSettingsApi
      .get()
      .then((r) => {
        setSettings(r.data);
        setDraft(r.data);
        setHasSaved(true);
      })
      .catch(() => {
        setHasSaved(false);
      })
      .finally(() => setLoading(false));
  }, []);

  const handleEdit = () => {
    setDraft({ ...settings });
    setEditing(true);
  };

  const handleCancel = () => {
    setDraft({ ...settings });
    setEditing(false);
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      const r = await alertSettingsApi.update(draft);
      setSettings(r.data);
      setDraft(r.data);
      setHasSaved(true);
      setEditing(false);
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <Card className="mt-6">
        <h2 className="mb-4 text-lg font-semibold text-slate-900">Настройки алертов</h2>
        <div className="flex items-center justify-center py-8">
          <div className="h-6 w-6 animate-spin rounded-full border-4 border-brand-200 border-t-brand-600" />
        </div>
      </Card>
    );
  }

  // Режим «ещё не настроено» или «редактирование»
  if (!hasSaved || editing) {
    const current = editing ? draft : draft;
    const setCurrent = editing ? setDraft : setDraft;

    return (
      <Card className="mt-6">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-slate-900">Настройки алертов</h2>
          {editing && (
            <button
              onClick={handleCancel}
              className="text-sm text-slate-500 hover:text-slate-700 transition-colors"
            >
              Отмена
            </button>
          )}
        </div>

        {!hasSaved && (
          <div className="mb-4 rounded-lg bg-blue-50 px-4 py-3">
            <p className="text-sm text-blue-700">
              Настройте параметры алертов, чтобы получать уведомления о репутационных рисках на email и в систему.
            </p>
          </div>
        )}

        <div className="flex items-center justify-between rounded-lg bg-slate-50 px-4 py-3 mb-4">
          <div>
            <p className="text-sm font-medium text-slate-900">Уведомления</p>
            <p className="text-xs text-slate-500">Получать сигналы при ухудшении репутации</p>
          </div>
          <button
            onClick={() => setCurrent((s) => ({ ...s, is_enabled: !s.is_enabled }))}
            className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors ${current.is_enabled ? "bg-brand-600" : "bg-slate-300"}`}
          >
            <span className={`inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform ${current.is_enabled ? "translate-x-6" : "translate-x-1"}`} />
          </button>
        </div>

        <div className="grid gap-4 sm:grid-cols-3">
          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">
              Порог скора (алерт если ниже)
            </label>
            <input
              type="number" min={0} max={100} step={1}
              value={current.score_threshold}
              onChange={(e) => setCurrent((s) => ({ ...s, score_threshold: Number(e.target.value) }))}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-900 focus:border-brand-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">
              Множитель всплеска негатива
            </label>
            <input
              type="number" min={1} max={10} step={0.5}
              value={current.negative_spike_factor}
              onChange={(e) => setCurrent((s) => ({ ...s, negative_spike_factor: Number(e.target.value) }))}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-900 focus:border-brand-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">
              Мин. негативных новостей за 24ч
            </label>
            <input
              type="number" min={1} max={50} step={1}
              value={current.negative_spike_min}
              onChange={(e) => setCurrent((s) => ({ ...s, negative_spike_min: Number(e.target.value) }))}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-900 focus:border-brand-500 focus:outline-none"
            />
          </div>
        </div>

        <div className="flex justify-end pt-4">
          <Button onClick={handleSave} loading={saving}>
            Сохранить настройки
          </Button>
        </div>
      </Card>
    );
  }

  // Режим «просмотр сохранённых настроек»
  return (
    <Card className="mt-6">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-lg font-semibold text-slate-900">Настройки алертов</h2>
        <Button variant="outline" size="sm" onClick={handleEdit}>
          Изменить
        </Button>
      </div>

      <div className="flex items-center justify-between rounded-lg bg-slate-50 px-4 py-3 mb-4">
        <div>
          <p className="text-sm font-medium text-slate-900">Уведомления</p>
          <p className="text-xs text-slate-500">Получать сигналы при ухудшении репутации</p>
        </div>
        <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${
          settings.is_enabled
            ? "bg-green-100 text-green-700"
            : "bg-slate-100 text-slate-500"
        }`}>
          {settings.is_enabled ? "Включены" : "Отключены"}
        </span>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-lg bg-slate-50 px-4 py-3">
          <p className="text-xs font-medium text-slate-500">Порог скора</p>
          <p className="mt-1 text-lg font-semibold text-slate-900">{settings.score_threshold}</p>
          <p className="text-xs text-slate-400">Алерт если скор ниже</p>
        </div>
        <div className="rounded-lg bg-slate-50 px-4 py-3">
          <p className="text-xs font-medium text-slate-500">Множитель всплеска</p>
          <p className="mt-1 text-lg font-semibold text-slate-900">{settings.negative_spike_factor}x</p>
          <p className="text-xs text-slate-400">Отклонение от среднего</p>
        </div>
        <div className="rounded-lg bg-slate-50 px-4 py-3">
          <p className="text-xs font-medium text-slate-500">Мин. негативных за 24ч</p>
          <p className="mt-1 text-lg font-semibold text-slate-900">{settings.negative_spike_min}</p>
          <p className="text-xs text-slate-400">Минимум для срабатывания</p>
        </div>
      </div>
    </Card>
  );
}
