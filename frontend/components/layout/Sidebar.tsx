"use client";

import { usePathname } from "next/navigation";
import Link from "next/link";
import { NAV_ITEMS } from "@/components/layout/nav";
import { Icons } from "@/components/ui/icons";
import { useAuth } from "@/components/layout/auth-context";
import type { NavItem } from "@/components/layout/nav";

interface SidebarProps {
  className?: string;
}

export default function Sidebar({ className }: SidebarProps) {
  const pathname = usePathname();
  const { logout, userEmail } = useAuth();

  return (
    <aside
      className={`sidebar ${className || ""}`}
      aria-label="Main navigation"
    >
      <div className="sidebar-brand" aria-label="RelateIQ brand">
        <div className="brand-icon">R</div>
        <div>
          <div className="brand-name">RelateIQ</div>
          <div className="brand-label">WooCommerce CRM</div>
        </div>
      </div>

      <nav className="sidebar-nav">
        {NAV_ITEMS.map((item: NavItem) => {
          const isActive = pathname === item.href || (item.key === "Dashboard" && pathname === "/");
          return (
            <Link
              key={item.key}
              href={item.href}
              className={`nav-item ${isActive ? "active" : ""}`}
              aria-current={isActive ? "page" : undefined}
            >
              <span className="nav-icon">{item.icon}</span>
              {item.label}
            </Link>
          );
        })}
      </nav>

      <div className="sidebar-footer">
        <div className="sidebar-user">
          <div className="sidebar-user-avatar">
            {userEmail ? userEmail[0].toUpperCase() : "A"}
          </div>
          <div className="sidebar-user-info">
            <div className="sidebar-user-name">{userEmail || "Admin"}</div>
            <div className="sidebar-user-role">Administrator</div>
          </div>
          <button
            className="btn-logout"
            onClick={logout}
            aria-label="Sign out"
          >
            {Icons.logout}
            Sign out
          </button>
        </div>
      </div>
    </aside>
  );
}
