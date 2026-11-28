import "./globals.css";

export const metadata = {
  title: "WooCommerce CRM",
  description: "AI-powered WooCommerce customer management",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

