import { useEffect, useRef, useState } from "react";
import { companiesApi, type BulkImportResult, type Company } from "@/api/companies";
import Card from "@/components/ui/Card";
import Button from "@/components/ui/Button";
import Input from "@/components/ui/Input";
import Alert from "@/components/ui/Alert";

export default function CompaniesPage() {
  const [companies, setCompanies] = useState<Company[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [newName, setNewName] = useState("");
  const [newInn, setNewInn] = useState("");
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [search, setSearch] = useState("");

  const fileInputRef = useRef<HTMLInputElement>(null);
  const [importing, setImporting] = useState(false);
  const [importResult, setImportResult] = useState<BulkImportResult | null>(null);

  useEffect(() => {
    fetchCompanies();
  }, []);

  const fetchCompanies = async () => {
    setLoading(true);
    try {
      const res = await companiesApi.list();
      setCompanies(res.data);
    } catch {
      setError("Не удалось загрузить список компаний");
    }
    setLoading(false);
  };

  const handleAdd = async () => {
    if (!newName.trim() || !newInn.trim()) return;
    setSaving(true);
    setError(null);
    try {
      const res = await companiesApi.add({ inn: newInn.trim(), name: newName.trim() });
      setCompanies((prev) => [res.data, ...prev]);
      setShowForm(false);
      setNewName("");
      setNewInn("");
    } catch (err: any) {
      setError(err.response?.data?.detail || "Ошибка при добавлении компании");
    }
    setSaving(false);
  };

  const handleRemove = async (id: number) => {
    setDeletingId(id);
    try {
      await companiesApi.remove(id);
      setCompanies((prev) => prev.filter((c) => c.id !== id));
    } catch {
      setError("Не удалось удалить компанию");
    }
    setDeletingId(null);
  };

  const ALLOWED_EXTENSIONS = [".csv", ".xlsx"];
  const MAX_FILE_SIZE_MB = 5;

  const handleImportFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    e.target.value = "";

    // Проверка расширения
    const ext = file.name.substring(file.name.lastIndexOf(".")).toLowerCase();
    if (!ALLOWED_EXTENSIONS.includes(ext)) {
      setError(`Неподдерживаемый формат файла «${ext}». Загрузите файл .csv или .xlsx`);
      return;
    }

    // Проверка размера
    if (file.size > MAX_FILE_SIZE_MB * 1024 * 1024) {
      setError(`Файл слишком большой (${(file.size / 1024 / 1024).toFixed(1)} МБ). Максимум ${MAX_FILE_SIZE_MB} МБ`);
      return;
    }

    // Проверка что файл не пустой
    if (file.size === 0) {
      setError("Файл пустой. Загрузите файл с данными");
      return;
    }

    setImporting(true);
    setImportResult(null);
    setError(null);
    try {
      const res = await companiesApi.bulkImport(file);
      setImportResult(res.data);
      if (res.data.added.length > 0) {
        setCompanies((prev) => [...res.data.added, ...prev]);
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || "Ошибка при импорте файла");
    }
    setImporting(false);
  };

  const filtered = companies.filter((c) => {
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    return c.name.toLowerCase().includes(q) || c.inn.includes(q);
  });

  return (
    <div className="p-6 lg:p-8">
      <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Компании</h1>
          <p className="mt-1 text-sm text-slate-500">
            Компании для мониторинга репутации
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {companies.length > 1 && (
            <div className="relative">
              <svg className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400"
                   fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-5.197-5.197m0 0A7.5 7.5 0 105.196 5.196a7.5 7.5 0 0010.607 10.607z" />
              </svg>
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Поиск..."
                className="w-44 rounded-lg border border-slate-200 bg-white py-2 pl-8 pr-7 text-sm text-slate-900 placeholder-slate-400 focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-100"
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
          <input
            ref={fileInputRef}
            type="file"
            accept=".xlsx,.csv"
            className="hidden"
            onChange={handleImportFile}
          />
          <Button
            variant="outline"
            onClick={() => fileInputRef.current?.click()}
            loading={importing}
          >
            Загрузить из файла
          </Button>
          <Button onClick={() => { setShowForm(!showForm); setError(null); }}>
            {showForm ? "Отмена" : "+ Добавить компанию"}
          </Button>
        </div>
      </div>

      {error && (
        <Alert variant="error" onClose={() => setError(null)} className="mb-4">
          {error}
        </Alert>
      )}

      {importResult && (
        <Card className="mb-6">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-base font-semibold text-slate-900">Результат импорта</h2>
            <button
              onClick={() => setImportResult(null)}
              className="text-slate-400 hover:text-slate-600 text-lg leading-none"
            >
              ✕
            </button>
          </div>
          <div className="flex gap-4 mb-4 text-sm">
            <span className="flex items-center gap-1.5 font-medium text-green-700">
              <span className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-green-100 text-xs">✓</span>
              Добавлено: {importResult.added.length}
            </span>
            <span className="flex items-center gap-1.5 font-medium text-amber-700">
              <span className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-amber-100 text-xs">—</span>
              Пропущено: {importResult.skipped.length}
            </span>
            <span className="flex items-center gap-1.5 font-medium text-red-700">
              <span className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-red-100 text-xs">✗</span>
              Ошибок: {importResult.errors.length}
            </span>
          </div>
          {(importResult.skipped.length > 0 || importResult.errors.length > 0) && (
            <div className="divide-y divide-slate-100 rounded-lg border border-slate-200 text-sm overflow-hidden">
              {importResult.skipped.map((s) => (
                <div key={`skip-${s.row}`} className="flex items-start gap-3 px-3 py-2 bg-amber-50">
                  <span className="mt-0.5 shrink-0 text-amber-500">—</span>
                  <div className="min-w-0">
                    <span className="font-medium text-slate-800">{s.name}</span>
                    <span className="ml-2 text-slate-500">ИНН {s.inn}</span>
                    <p className="text-xs text-amber-600 mt-0.5">{s.reason}</p>
                  </div>
                  <span className="ml-auto shrink-0 text-xs text-slate-400">стр. {s.row}</span>
                </div>
              ))}
              {importResult.errors.map((e) => (
                <div key={`err-${e.row}`} className="flex items-start gap-3 px-3 py-2 bg-red-50">
                  <span className="mt-0.5 shrink-0 text-red-500">✗</span>
                  <div className="min-w-0">
                    <span className="font-medium text-slate-800">{e.name ?? "—"}</span>
                    {e.inn && <span className="ml-2 text-slate-500">ИНН {e.inn}</span>}
                    <p className="text-xs text-red-600 mt-0.5">{e.reason}</p>
                  </div>
                  <span className="ml-auto shrink-0 text-xs text-slate-400">стр. {e.row}</span>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {showForm && (
        <Card className="mb-6 max-w-lg">
          <h2 className="mb-4 text-base font-semibold text-slate-900">Новая компания</h2>
          <div className="space-y-3">
            <Input
              label="Название компании"
              placeholder="ООО «Пример»"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
            />
            <Input
              label="ИНН"
              placeholder="7712345678"
              value={newInn}
              onChange={(e) => setNewInn(e.target.value.replace(/\D/g, ""))}
              maxLength={12}
            />
            <div className="flex justify-end gap-2 pt-1">
              <Button variant="outline" onClick={() => setShowForm(false)}>
                Отмена
              </Button>
              <Button
                onClick={handleAdd}
                loading={saving}
                disabled={!newName.trim() || newInn.trim().length < 10}
              >
                Добавить
              </Button>
            </div>
          </div>
        </Card>
      )}

      {loading ? (
        <div className="flex items-center justify-center py-16">
          <div className="h-8 w-8 animate-spin rounded-full border-4 border-brand-200 border-t-brand-600" />
        </div>
      ) : companies.length === 0 ? (
        <Card className="py-14 text-center">
          <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-slate-100">
            <svg className="h-8 w-8 text-slate-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M3.75 21h16.5M4.5 3h15M5.25 3v18m13.5-18v18M9 6.75h1.5m-1.5 3h1.5m-1.5 3h1.5m3-6H15m-1.5 3H15m-1.5 3H15M9 21v-3.375c0-.621.504-1.125 1.125-1.125h3.75c.621 0 1.125.504 1.125 1.125V21" />
            </svg>
          </div>
          <h3 className="text-base font-semibold text-slate-900">Нет компаний</h3>
          <p className="mt-1.5 text-sm text-slate-500">
            Добавьте компанию, чтобы начать мониторинг её репутации
          </p>
          <Button className="mt-5" onClick={() => setShowForm(true)}>
            + Добавить первую компанию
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
            <Card key={c.id}>
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <h3 className="truncate font-semibold text-slate-900">{c.name}</h3>
                  <p className="mt-0.5 text-sm text-slate-500">ИНН: {c.inn}</p>
                  <p className="mt-1 text-xs text-slate-400">
                    Добавлена {new Date(c.created_at).toLocaleDateString("ru-RU")}
                  </p>
                </div>
                <div className="flex shrink-0 flex-col items-end gap-2">
                  <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                    c.is_active ? "bg-green-100 text-green-700" : "bg-slate-100 text-slate-500"
                  }`}>
                    {c.is_active ? "Активна" : "Неактивна"}
                  </span>
                  <button
                    onClick={() => handleRemove(c.id)}
                    disabled={deletingId === c.id}
                    className="text-xs text-slate-400 hover:text-red-600 transition-colors disabled:opacity-50"
                  >
                    {deletingId === c.id ? "Удаление..." : "Удалить"}
                  </button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
