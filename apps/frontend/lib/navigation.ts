export type NavItem = {
  href: string;
  label: string;
  /** Sprint waarin de pagina beschikbaar wordt; ontbreekt = al beschikbaar. */
  plannedSprint?: number;
};

export const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "Overzicht" },
  { href: "/transacties", label: "Transacties" },
  { href: "/budgetten", label: "Budgetten" },
  { href: "/abonnementen", label: "Abonnementen" },
  { href: "/besparen", label: "Besparen" },
  { href: "/cashflow", label: "Cashflow" },
  { href: "/gezin", label: "Gezin" },
  { href: "/spaardoelen", label: "Spaardoelen" },
  { href: "/rekeningen", label: "Rekeningen" },
  { href: "/categorieen", label: "Categorieën" },
  { href: "/import", label: "Import" },
  { href: "/gegevens", label: "Gegevens" },
  { href: "/rapporten", label: "Rapporten" },
  { href: "/meldingen", label: "Meldingen" },
  { href: "/systeem", label: "Systeem" },
  { href: "/plan", label: "Plan en betaling" },
  { href: "/account", label: "Account" },
];
