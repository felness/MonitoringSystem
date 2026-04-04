import { Link } from "react-router-dom";
import Card from "@/components/ui/Card";
import Button from "@/components/ui/Button";

export default function RegisterSuccessPage() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-slate-50 to-blue-50 px-4">
      <div className="w-full max-w-md text-center">
        <Card padding="lg">
          <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-green-100">
            <svg className="h-8 w-8 text-green-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M21.75 6.75v10.5a2.25 2.25 0 01-2.25 2.25h-15a2.25 2.25 0 01-2.25-2.25V6.75m19.5 0A2.25 2.25 0 0019.5 4.5h-15a2.25 2.25 0 00-2.25 2.25m19.5 0v.243a2.25 2.25 0 01-1.07 1.916l-7.5 4.615a2.25 2.25 0 01-2.36 0L3.32 8.91a2.25 2.25 0 01-1.07-1.916V6.75" />
            </svg>
          </div>
          <h1 className="text-xl font-bold text-slate-900">Проверьте почту</h1>
          <p className="mt-3 text-sm text-slate-600">
            Мы отправили письмо с ссылкой для подтверждения на ваш email.
            Перейдите по ссылке, чтобы активировать аккаунт.
          </p>
          <p className="mt-2 text-xs text-slate-400">
            Не получили письмо? Проверьте папку «Спам» или войдите и запросите повторную отправку.
          </p>
          <Link to="/login" className="mt-6 inline-block">
            <Button variant="primary" size="lg">
              Перейти к входу
            </Button>
          </Link>
        </Card>
      </div>
    </div>
  );
}
