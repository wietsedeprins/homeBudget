import type { Metadata } from "next";

import { CategoriesPage } from "@/features/categories/CategoriesPage";

export const metadata: Metadata = { title: "Categorieën – FinanceOS" };

export default function Page() {
  return (
    <>
      <header className="page-header">
        <h1>Categorieën en regels</h1>
      </header>
      <CategoriesPage />
    </>
  );
}
