import { Icons, Icon } from "@/components/ui/icons";

export interface NavItem {
  key: string;
  label: string;
  icon: Icon;
  href: string;
}

export const NAV_ITEMS: NavItem[] = [
  { key: "Dashboard", label: "Dashboard", icon: Icons.dashboard, href: "/" },
  { key: "Customers", label: "Customers", icon: Icons.customers, href: "/customers" },
  { key: "Orders", label: "Orders", icon: Icons.orders, href: "/orders" },
  { key: "Segments", label: "Segments", icon: Icons.analytics, href: "/segments" },
  { key: "Communications", label: "Communications", icon: Icons.mail, href: "/communications" },
  { key: "Approvals", label: "Approval queue", icon: Icons.approvals, href: "/approvals" },
  { key: "Sync", label: "Integrations", icon: Icons.sync, href: "/settings/integrations" },
  { key: "Assistant", label: "AI assistant", icon: Icons.agent, href: "/assistant" },
];
