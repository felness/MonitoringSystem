import { useEffect } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { useAuthStore } from "@/store/authStore";
import ProtectedRoute from "@/components/ProtectedRoute";
import Layout from "@/components/Layout";
import LoginPage from "@/pages/auth/LoginPage";
import RegisterPage from "@/pages/auth/RegisterPage";
import RegisterSuccessPage from "@/pages/auth/RegisterSuccessPage";
import VerifyEmailPage from "@/pages/auth/VerifyEmailPage";
import CabinetPage from "@/pages/cabinet/CabinetPage";
import ProfilePage from "@/pages/cabinet/ProfilePage";
import CompaniesPage from "@/pages/cabinet/CompaniesPage";
import MonitoringPage from "@/pages/cabinet/MonitoringPage";
import MonitoringDetailPage from "@/pages/cabinet/MonitoringDetailPage";
import DashboardPage from "@/pages/cabinet/DashboardPage";
import SourcesPage from "@/pages/cabinet/SourcesPage";
import NotFoundPage from "@/pages/NotFoundPage";

export default function App() {
  const { isAuthenticated, fetchUser } = useAuthStore();

  useEffect(() => {
    if (isAuthenticated) {
      fetchUser();
    }
  }, []);

  return (
    <BrowserRouter>
      <Routes>
        {/* Public */}
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/register-success" element={<RegisterSuccessPage />} />
        <Route path="/verify-email" element={<VerifyEmailPage />} />

        {/* Protected — Cabinet */}
        <Route
          path="/cabinet"
          element={
            <ProtectedRoute>
              <Layout />
            </ProtectedRoute>
          }
        >
          <Route index element={<CabinetPage />} />
          <Route path="profile" element={<ProfilePage />} />
          <Route path="companies" element={<CompaniesPage />} />
          <Route path="monitoring" element={<MonitoringPage />} />
          <Route path="monitoring/:id" element={<MonitoringDetailPage />} />
          <Route path="dashboard" element={<DashboardPage />} />
          <Route path="sources" element={<SourcesPage />} />
        </Route>

        {/* Redirects */}
        <Route path="/" element={<Navigate to={isAuthenticated ? "/cabinet" : "/login"} replace />} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </BrowserRouter>
  );
}
