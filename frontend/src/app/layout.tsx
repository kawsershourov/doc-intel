import type { Metadata } from "next";
import { Public_Sans } from "next/font/google";
import Link from "next/link";
import { Suspense } from "react";

import { Nav, NavFallback } from "../components/Nav";
import "./globals.css";
import { Providers } from "./providers";

const publicSans = Public_Sans({ variable: "--font-public-sans", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Invoice desk",
  description: "Upload invoices, review what was extracted, and reconcile documents.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${publicSans.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col">
        <Providers>
          <header className="border-b border-rule bg-sheet">
            <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-8 gap-y-2 px-4 py-3 sm:px-6">
              <Link href="/" className="flex items-center gap-2 font-semibold tracking-tight text-ink">
                <svg aria-hidden width="20" height="20" viewBox="0 0 20 20" className="text-carbon">
                  <rect x="3" y="2" width="12" height="15" rx="1.5" fill="none" stroke="currentColor" strokeWidth="1.6" />
                  <rect x="6" y="4.5" width="12" height="14" rx="1.5" fill="var(--color-sheet)" stroke="currentColor" strokeWidth="1.6" />
                  <path d="M8.5 9h7M8.5 12h7M8.5 15h4" stroke="currentColor" strokeWidth="1.4" />
                </svg>
                Invoice desk
              </Link>
              <Suspense fallback={<NavFallback />}>
                <Nav />
              </Suspense>
            </div>
          </header>
          <main className="mx-auto w-full min-w-0 max-w-7xl flex-1 px-4 py-6 sm:px-6 sm:py-8">{children}</main>
        </Providers>
      </body>
    </html>
  );
}
