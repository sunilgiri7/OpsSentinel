import {GeistMono} from "geist/font/mono";
import {GeistSans} from "geist/font/sans";
import type {Metadata, Viewport} from "next";
import type {ReactNode} from "react";
import {Providers} from "@/components/providers";
import "./globals.css";

export const metadata: Metadata = {
  title: {default: "OpsSentinel", template: "%s · OpsSentinel"},
  description: "Always-on contract assurance for facility maintenance.",
};
export const viewport: Viewport = {
  themeColor: [{media: "(prefers-color-scheme: light)", color: "#f5f6f8"}, {media: "(prefers-color-scheme: dark)", color: "#090c0f"}],
};

// Apply the stored theme before first paint to avoid a light/dark flash.
const themeScript = `try{var t=localStorage.getItem("opssentinel-theme");var d=t==="dark"||(t!=="light"&&matchMedia("(prefers-color-scheme: dark)").matches);if(d)document.documentElement.classList.add("dark")}catch(e){}`;

export default function RootLayout({children}: {children: ReactNode}) {
  return (
    <html lang="en" className={`${GeistSans.variable} ${GeistMono.variable}`} suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{__html: themeScript}} /></head>
      <body className="font-sans"><Providers>{children}</Providers></body>
    </html>
  );
}
