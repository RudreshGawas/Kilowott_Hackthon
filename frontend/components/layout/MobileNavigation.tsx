"use client";

import { usePathname } from "next/navigation";
import Link from "next/link";
import { NAV_ITEMS } from "@/components/layout/nav";
import { Icons } from "@/components/ui/icons";
import type { NavItem } from "@/components/layout/nav";

interface MobileNavigationProps {
  className?: string;
}

export default function MobileNavigation({ className }: MobileNavigationProps) {
  const pathname = usePathname();

  return (
    <nav className={`mobile-nav ${className || ""}`}>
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
  );
}
