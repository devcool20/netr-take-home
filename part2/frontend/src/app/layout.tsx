import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Peakfuel · QuickShelf Morning Brief",
  description:
    "Executive quick-commerce shelf visibility, data trust gate, and grounded Gemini AI assistant for Peakfuel.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={inter.variable}>
      <body className="min-h-screen bg-canvas-background font-sans text-text-primary antialiased">
        {children}
      </body>
    </html>
  );
}
