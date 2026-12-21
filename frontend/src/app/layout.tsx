import type { Metadata } from "next";
import type { ReactNode } from "react";

import { AppPreferencesProvider } from "@/lib/theme";

import "./globals.css";

export const metadata: Metadata = {
  title: "Synaptix — Document Intelligence Workspace",
  description:
    "Document intelligence workspace for summaries, source-verified Q&A, structured insights, and analytics.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: ReactNode }>) {
  return (
    <html lang="en" className="light" suppressHydrationWarning>
      <body className="min-h-screen antialiased">
        <AppPreferencesProvider>{children}</AppPreferencesProvider>
      </body>
    </html>
  );
}
