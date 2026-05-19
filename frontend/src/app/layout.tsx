import type { Metadata } from "next";
import { Providers } from "@/lib/query-client";
import "./globals.css";

export const metadata: Metadata = {
  title: "学习领航员 · Navigator",
  description: "StudyPilot — 你的学习领航员，掌控学习航向",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="zh-CN">
      <body className="antialiased">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
