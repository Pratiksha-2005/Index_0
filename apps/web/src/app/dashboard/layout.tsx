"use client";

import type { ReactNode } from "react";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { DashboardShell } from "@/components/dashboard/DashboardShell";
import { OrganizationProvider } from "@/context/organization-context";

export default function DashboardLayout({ children }: { children: ReactNode }) {
  return (
    <ProtectedRoute>
      <OrganizationProvider>
        <DashboardShell>{children}</DashboardShell>
      </OrganizationProvider>
    </ProtectedRoute>
  );
}
