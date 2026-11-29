"use client";

import { useEffect } from "react";
import { useRouter, usePathname } from "next/navigation";
import { useAuth } from "@/components/layout/auth-context";
import Sidebar from "@/components/layout/Sidebar";
import Topbar from "@/components/layout/Topbar";
import MobileNavigation from "@/components/layout/MobileNavigation";

interface AppShellProps {
  children: React.ReactNode;
}

export default function AppShell({ children }: AppShellProps) {
  const router = useRouter();
  const pathname = usePathname();
  const { token, loading } = useAuth();

  useEffect(() => {
    if (!loading && !token && pathname !== "/login") {
      router.replace("/login");
    }
  }, [token, loading, pathname, router]);

  if (loading) return null;

  if (!token) {
    if (pathname === "/login") return <>{children}</>;
    return null;
  }

  return (
    <div className="app-layout">
      <Sidebar />
      <main className="main-content">
        <Topbar title="RelateIQ" breadcrumb={[{ label: "Workspace", href: "/" }]} />
        <MobileNavigation />
        <div className="page-content">{children}</div>
      </main>
    </div>
  );
}
