"use client";

import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatAmount } from "@/lib/money";

import type { MonthBar } from "./chartData";

const LABELS: Record<string, string> = { income: "Inkomsten", expenses: "Uitgaven", net: "Netto" };

function ChartTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: { payload: MonthBar }[];
}) {
  if (!active || !payload?.length) return null;
  const { raw, label } = payload[0].payload;
  return (
    <div className="card" style={{ padding: "0.5rem 0.75rem", fontSize: "0.85rem" }}>
      <strong>{label}</strong>
      <div>Inkomsten: {formatAmount(raw.income)}</div>
      <div>Uitgaven: {formatAmount(raw.expenses)}</div>
      <div>Netto: {formatAmount(raw.net)}</div>
    </div>
  );
}

const axisEuro = (value: number) => `€ ${Math.round(value).toLocaleString("nl-BE")}`;

export function IncomeExpenseChart({ data }: { data: MonthBar[] }) {
  return (
    <div className="chart" role="img" aria-label="Inkomsten en uitgaven per maand">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 8 }}>
          <CartesianGrid stroke="#e9eef1" vertical={false} />
          <XAxis dataKey="label" tickLine={false} axisLine={false} fontSize={12} />
          <YAxis tickFormatter={axisEuro} tickLine={false} axisLine={false} fontSize={12} width={70} />
          <Tooltip content={<ChartTooltip />} />
          <Legend formatter={(value: string) => LABELS[value] ?? value} />
          <Bar dataKey="income" fill="#2e8b57" radius={[3, 3, 0, 0]} isAnimationActive={false} />
          <Bar dataKey="expenses" fill="#d1603d" radius={[3, 3, 0, 0]} isAnimationActive={false} />
          <Line dataKey="net" stroke="#1b2a35" strokeWidth={2} dot={{ r: 3 }} isAnimationActive={false} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
