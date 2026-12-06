"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/", label: "Documents" },
  { href: "/review", label: "Review" },
  { href: "/search", label: "Search" },
  { href: "/reconcile", label: "Reconcile" },
];

export function Nav() {
  const path = usePathname();
  return (
    <nav aria-label="Main" className="-mx-1 flex max-w-full gap-1 overflow-x-auto">
      {LINKS.map(({ href, label }) => {
        const active = href === "/" ? path === "/" || path.startsWith("/documents") : path.startsWith(href);
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={`shrink-0 rounded px-3 py-1.5 text-sm font-medium transition-colors ${
              active ? "bg-carbon-wash text-carbon-deep" : "text-ink-soft hover:bg-paper hover:text-ink"
            }`}
          >
            {label}
          </Link>
        );
      })}
    </nav>
  );
}

export function NavFallback() {
  return <nav aria-label="Main" className="h-8" />;
}
