import "./globals.css";
import { AuthProvider } from "@/components/layout/auth-context";

export const metadata = {
  title: "RelateIQ — WooCommerce CRM",
  description: "AI-powered CRM for WooCommerce: customer profiles, order tracking, communications, and AI-assisted insights.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap"
          rel="stylesheet"
        />
      </head>
      <body>
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
