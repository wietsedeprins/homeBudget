import Link from "next/link";

import { NAV_ITEMS } from "@/lib/navigation";

export function Sidebar() {
  return (
    <nav className="sidebar" aria-label="Hoofdnavigatie">
      <div className="brand">
        Finance<span>OS</span>
      </div>
      <ul>
        {NAV_ITEMS.map((item) =>
          item.plannedSprint === undefined ? (
            <li key={item.href}>
              <Link href={item.href}>{item.label}</Link>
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
    </nav>
  );
}
