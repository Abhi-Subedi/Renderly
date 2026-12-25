import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Renderly",
  description: "Upload a 3D model and generate professional product images.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
