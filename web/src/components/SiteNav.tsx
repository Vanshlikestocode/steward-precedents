"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS: { href: string; label: string; short?: string }[] = [
  { href: "/", label: "Look up" },
  { href: "/exam", label: "Abu Dhabi exam", short: "Exam" },
  { href: "/scorecard", label: "Scorecard" },
];

export function SiteNav() {
  const path = usePathname();
  return (
    <header className="border-b border-line bg-concrete">
      <nav className="mx-auto flex max-w-[1440px] items-center gap-4 px-4 py-3 sm:gap-6 sm:px-6" aria-label="Main">
        <Link href="/" className="mr-auto flex items-center gap-2 font-bold tracking-tight">
          <Mark />
          <span className="text-lg">Precedent</span>
          <span className="hidden text-sm font-normal text-muted md:inline">F1 stewards&apos; decisions, free to search</span>
        </Link>
        {LINKS.map((l) => {
          const on = l.href === "/" ? path === "/" : path.startsWith(l.href);
          return (
            <Link key={l.href} href={l.href} aria-current={on ? "page" : undefined}
              className={`cond whitespace-nowrap py-1 text-[15px] font-medium underline-offset-[6px] ${on ? "text-asphalt underline decoration-kerb decoration-2" : "text-muted hover:text-asphalt"}`}>
              {l.short ? (
                <>
                  <span className="sm:hidden">{l.short}</span>
                  <span className="hidden sm:inline">{l.label}</span>
                </>
              ) : l.label}
            </Link>
          );
        })}
      </nav>
    </header>
  );
}

// a kerb: the one place the accent is decorative, as the logo
function Mark() {
  return (
    <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden>
      <rect x="1" y="1" width="20" height="20" rx="3" fill="var(--color-asphalt)" />
      {[0, 1, 2, 3].map((i) => (
        <rect key={i} x={3 + i * 4.5} y="14" width="4" height="5" fill={i % 2 ? "var(--color-paper)" : "var(--color-kerb)"} />
      ))}
    </svg>
  );
}
