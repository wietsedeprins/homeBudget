"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { NAV_ITEMS } from "@/lib/navigation";

type Props = {
  username?: string | null;
  householdName?: string | null;
  onLogout?: () => void;
  unread?: number;
};

export function Sidebar({
  username,
  householdName,
  onLogout,
  unread = 0,
}: Props) {
  const pathname = usePathname();
  return (
    <nav className="sidebar" aria-label="Hoofdnavigatie">
      <div className="brand">
        Finance<span>OS</span>
      </div>
      <ul>
        {NAV_ITEMS.map((item) =>
          item.plannedSprint === undefined ? (
            <li key={item.href}>
              <Link
                href={item.href}
                aria-current={pathname === item.href ? "page" : undefined}
              >
                {item.label}
                {item.href === "/meldingen" && unread > 0 ? (
                  <span
                    className="nav-count"
                    aria-label={`${unread} ongelezen`}
                  >
                    {unread > 99 ? "99+" : unread}
                  </span>
                ) : null}
              </Link>
            </li>
          ) : (
            <li key={item.href}>
              <span className="nav-disabled" aria-disabled="true">
                {item.label}
                <small>Sprint {item.plannedSprint}</small>
              </span>
            </li>
          ),
        )}
      </ul>
      {username && onLogout ? (
        <div className="sidebar-user">
          <span>
            {username}
            {householdName ? (
              <small className="muted"> · {householdName}</small>
            ) : null}
          </span>
          <button type="button" className="link-button" onClick={onLogout}>
            Afmelden
          </button>
        </div>
      ) : null}
    </nav>
  );
}
