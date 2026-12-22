import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "HỒ SƠ VĨ MÔ Studio | Tạo Video Phân Tích Vĩ Mô & Tài Chính",
  description: "Studio chuyên biệt dựng video dọc 1080x1920 phong cách Hồ Sơ Vĩ Mô",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="vi">
      <body className="min-h-screen bg-[#0B1018] text-slate-100 antialiased selection:bg-amber-400/30">
        {children}
      </body>
    </html>
  );
}
