import { FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuthStore } from "@/store/authStore";
import Button from "@/components/ui/Button";
import Input from "@/components/ui/Input";
import Card from "@/components/ui/Card";
import Alert from "@/components/ui/Alert";
import type { AccountType } from "@/types";

export default function RegisterPage() {
  const navigate = useNavigate();
  const { registerIndividual, registerLegalEntity, isLoading, error, clearError } = useAuthStore();

  const [accountType, setAccountType] = useState<AccountType>("individual");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [passwordConfirm, setPasswordConfirm] = useState("");

  // Individual fields
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [patronymic, setPatronymic] = useState("");
  const [phone, setPhone] = useState("");

  // Legal entity fields
  const [companyName, setCompanyName] = useState("");
  const [inn, setInn] = useState("");
  const [ogrn, setOgrn] = useState("");
  const [kpp, setKpp] = useState("");
  const [legalAddress, setLegalAddress] = useState("");
  const [contactPerson, setContactPerson] = useState("");
  const [position, setPosition] = useState("");

  const [localError, setLocalError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setLocalError(null);

    if (password !== passwordConfirm) {
      setLocalError("Пароли не совпадают");
      return;
    }

    try {
      if (accountType === "individual") {
        await registerIndividual({
          email,
          password,
          first_name: firstName,
          last_name: lastName,
          patronymic: patronymic || undefined,
          phone: phone || undefined,
        });
      } else {
        await registerLegalEntity({
          email,
          password,
          company_name: companyName,
          inn,
          ogrn: ogrn || undefined,
          kpp: kpp || undefined,
          legal_address: legalAddress || undefined,
          contact_person: contactPerson,
          position: position || undefined,
          phone: phone || undefined,
        });
      }
      navigate("/register-success");
    } catch {
      // error handled by store
    }
  };

  const displayError = localError || error;

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-slate-50 to-blue-50 px-4 py-8">
      <div className="w-full max-w-lg">
        <div className="mb-8 text-center">
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-600 text-xl font-bold text-white shadow-lg shadow-brand-200">
            RM
          </div>
          <h1 className="text-2xl font-bold text-slate-900">Регистрация</h1>
          <p className="mt-2 text-sm text-slate-500">Создайте аккаунт для мониторинга репутации</p>
        </div>

        <Card padding="lg">
          {displayError && (
            <Alert variant="error" onClose={() => { setLocalError(null); clearError(); }} className="mb-4">
              {displayError}
            </Alert>
          )}

          {/* Account type tabs */}
          <div className="mb-6 flex rounded-lg bg-slate-100 p-1">
            <button
              type="button"
              onClick={() => setAccountType("individual")}
              className={`flex-1 rounded-md py-2.5 text-sm font-medium transition-all ${
                accountType === "individual"
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-500 hover:text-slate-700"
              }`}
            >
              Физическое лицо
            </button>
            <button
              type="button"
              onClick={() => setAccountType("legal_entity")}
              className={`flex-1 rounded-md py-2.5 text-sm font-medium transition-all ${
                accountType === "legal_entity"
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-500 hover:text-slate-700"
              }`}
            >
              Юридическое лицо
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <Input
              label="Email"
              type="email"
              placeholder="user@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />

            <div className="grid grid-cols-2 gap-3">
              <Input
                label="Пароль"
                type="password"
                placeholder="Мин. 8 символов"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                minLength={8}
              />
              <Input
                label="Подтверждение"
                type="password"
                placeholder="Повторите пароль"
                value={passwordConfirm}
                onChange={(e) => setPasswordConfirm(e.target.value)}
                required
                minLength={8}
              />
            </div>

            <hr className="border-slate-200" />

            {accountType === "individual" ? (
              <>
                <div className="grid grid-cols-2 gap-3">
                  <Input
                    label="Фамилия"
                    placeholder="Иванов"
                    value={lastName}
                    onChange={(e) => setLastName(e.target.value)}
                    required
                  />
                  <Input
                    label="Имя"
                    placeholder="Иван"
                    value={firstName}
                    onChange={(e) => setFirstName(e.target.value)}
                    required
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <Input
                    label="Отчество"
                    placeholder="Иванович"
                    value={patronymic}
                    onChange={(e) => setPatronymic(e.target.value)}
                  />
                  <Input
                    label="Телефон"
                    type="tel"
                    placeholder="+7 (999) 123-45-67"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                  />
                </div>
              </>
            ) : (
              <>
                <Input
                  label="Название организации"
                  placeholder="ООО «Компания»"
                  value={companyName}
                  onChange={(e) => setCompanyName(e.target.value)}
                  required
                />
                <div className="grid grid-cols-3 gap-3">
                  <Input
                    label="ИНН"
                    placeholder="7712345678"
                    value={inn}
                    onChange={(e) => setInn(e.target.value)}
                    required
                    minLength={10}
                    maxLength={12}
                  />
                  <Input
                    label="ОГРН"
                    placeholder="1027700000000"
                    value={ogrn}
                    onChange={(e) => setOgrn(e.target.value)}
                    maxLength={15}
                  />
                  <Input
                    label="КПП"
                    placeholder="771201001"
                    value={kpp}
                    onChange={(e) => setKpp(e.target.value)}
                    maxLength={9}
                  />
                </div>
                <Input
                  label="Юридический адрес"
                  placeholder="г. Москва, ул. Примерная, д. 1"
                  value={legalAddress}
                  onChange={(e) => setLegalAddress(e.target.value)}
                />
                <div className="grid grid-cols-2 gap-3">
                  <Input
                    label="Контактное лицо"
                    placeholder="Иванов Иван Иванович"
                    value={contactPerson}
                    onChange={(e) => setContactPerson(e.target.value)}
                    required
                  />
                  <Input
                    label="Должность"
                    placeholder="Генеральный директор"
                    value={position}
                    onChange={(e) => setPosition(e.target.value)}
                  />
                </div>
                <Input
                  label="Телефон"
                  type="tel"
                  placeholder="+7 (999) 123-45-67"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                />
              </>
            )}

            <Button type="submit" loading={isLoading} className="w-full" size="lg">
              Зарегистрироваться
            </Button>
          </form>
        </Card>

        <p className="mt-6 text-center text-sm text-slate-500">
          Уже есть аккаунт?{" "}
          <Link to="/login" className="font-medium text-brand-600 hover:text-brand-700">
            Войти
          </Link>
        </p>
      </div>
    </div>
  );
}
