export type NavItem = {
  href: string;
  label: string;
  /** Sprint waarin de pagina beschikbaar wordt; ontbreekt = al beschikbaar. */
  plannedSprint?: number;
};

export const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "Overzicht" },
  { href: "/transacties", label: "Transacties", plannedSprint: 3 },
  { href: "/budgetten", label: "Budgetten", plannedSprint: 3 },
  { href: "/abonnementen", label: "Abonnementen", plannedSprint: 3 },
  { href: "/spaardoelen", label: "Spaardoelen", plannedSprint: 3 },
  { href: "/import", label: "Import", plannedSprint: 1 },
  { href: "/instellingen", label: "Instellingen", plannedSprint: 5 },
];
