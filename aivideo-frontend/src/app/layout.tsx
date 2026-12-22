import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";

const inter = Inter({ subsets: ["latin", "vietnamese"] });

export const metadata: Metadata = {
  title: "AI Video Studio — Tạo Video Ngắn TikTok Từ Link Mẫu & Prompt",
  description:
    "Dán link video mẫu + nhập ý tưởng của bạn để tạo video TikTok 9:16 đồ họa sắc nét với giọng đọc Nam/Nữ miền Bắc chuẩn.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="vi" className="dark">
      <body className={`${inter.className} bg-[#0B1018] text-slate-100 antialiased min-h-screen`}>
        {children}
      </body>
    </html>
  );
}
