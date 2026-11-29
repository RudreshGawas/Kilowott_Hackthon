"use client";

import { usePathname } from "next/navigation";

interface TopbarProps {
  className?: string;
  title: string;
  breadcrumb: { label: string; href: string }[];
}

export default function Topbar({ className, title, breadcrumb }: TopbarProps) {
  const pathname = usePathname();

  return (
    <header className={`top-header ${className || ""}`}>
      <div className="header-left">
        <div className="breadcrumb">
          {breadcrumb.map((crumb, i) => (
            <span key={`crumb-${i}`}>
              {i > 0 && <span className="breadcrumb-sep">/</span>}
              {crumb.label}
            </span>
          ))}
        </div>
        <h1 className="page-title">{title}</h1>
      </div>
      <div className="header-right" />
    </header>
  );
}
