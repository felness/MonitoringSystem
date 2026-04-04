import { Link } from "react-router-dom";
import Button from "@/components/ui/Button";

export default function NotFoundPage() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-slate-50 px-4 text-center">
      <p className="text-7xl font-bold text-brand-600">404</p>
      <h1 className="mt-4 text-2xl font-bold text-slate-900">Страница не найдена</h1>
      <p className="mt-2 text-sm text-slate-500">
        Запрашиваемая страница не существует или была перемещена.
      </p>
      <Link to="/" className="mt-8">
        <Button size="lg">На главную</Button>
      </Link>
    </div>
  );
}
