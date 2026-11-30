import { Navigate, Route, Routes } from "react-router-dom"

import { AppShell } from "@/components/app-shell"
import { ProtectedRoute } from "@/components/ProtectedRoute"
import { AccountsPage } from "@/pages/AccountsPage"
import { ClassifierPage } from "@/pages/ClassifierPage"
import { ConfirmEmailPage } from "@/pages/ConfirmEmailPage"
import { DashboardPage } from "@/pages/DashboardPage"
import { LoginPage } from "@/pages/LoginPage"
import { ProfilePage } from "@/pages/ProfilePage"
import { TagsPage } from "@/pages/TagsPage"
import { TransactionsPage } from "@/pages/TransactionsPage"

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/confirm-email" element={<ConfirmEmailPage />} />
      <Route
        path="/"
        element={
          <ProtectedRoute>
            <AppShell />
          </ProtectedRoute>
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="accounts" element={<AccountsPage />} />
        <Route path="transactions" element={<TransactionsPage />} />
        <Route path="tags" element={<TagsPage />} />
        <Route path="classifier" element={<ClassifierPage />} />
        <Route path="profile" element={<ProfilePage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export default AppRoutes
