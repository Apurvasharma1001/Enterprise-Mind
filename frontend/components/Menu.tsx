"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const PAGES = [
  { path: "/projects", name: "Projects" },
  { path: "/organization", name: "Organization" },
];

export function Menu() {
  const pathname = usePathname();

  return (
    <nav aria-label="Pages">
      {PAGES.map(({ path, name }) => (
        <Link
          key={path}
          href={path}
          aria-current={pathname.startsWith(path) ? "page" : undefined}
          className="block rounded-md px-3 py-2 text-slate-600 hover:bg-slate-100 aria-[current=page]:bg-blue-50 aria-[current=page]:font-medium aria-[current=page]:text-blue-800"
        >
          {name}
        </Link>
      ))}
    </nav>
  );
}
