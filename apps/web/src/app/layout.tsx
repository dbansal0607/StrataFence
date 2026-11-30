import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "StrataFence — Multi-Agent Security Runtime",
  description: "Intelligence can be distributed. Security cannot be fragmented.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-canvas font-sans text-ink antialiased">
        {children}
      </body>
    </html>
  );
}
