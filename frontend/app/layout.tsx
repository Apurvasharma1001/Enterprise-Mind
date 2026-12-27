import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: { default: "EnterpriseMind", template: "%s - EnterpriseMind" },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body className="bg-white text-slate-900 antialiased">{children}</body>
    </html>
  );
}
