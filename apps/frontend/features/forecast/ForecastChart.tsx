"use client";

import {
  Area,
  AreaChart,
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { ForecastPoint } from "@/lib/api";
import { formatAmount, formatDate, toChartValue } from "@/lib/money";

type ChartPoint = { label: string; value: number; raw: ForecastPoint };

/** Grafiekpunten: getallen enkel voor de afmetingen, tonen altijd met formatAmount(). */
export function toChartPoints(points: ForecastPoint[]): ChartPoint[] {
  return points.map((p) => ({
    label: formatDate(p.date).slice(0, 5),
    value: toChartValue(p.balance),
    raw: p,
  }));
}

function ChartTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: { payload: ChartPoint }[];
}) {
  if (!active || !payload?.length) return null;
  const { raw } = payload[0].payload;
  return (
    <div
      className="card"
      style={{ padding: "0.5rem 0.75rem", fontSize: "0.85rem" }}
    >
      <strong>{formatDate(raw.date)}</strong>
      <div>Verwacht saldo: {formatAmount(raw.balance)}</div>
    </div>
  );
}

const axisEuro = (value: number) =>
  `€ ${Math.round(value).toLocaleString("nl-BE")}`;

export function ForecastChart({
  points,
  threshold,
}: {
  points: ForecastPoint[];
  threshold: string | null;
}) {
  const data = toChartPoints(points);
  return (
    <div className="chart" role="img" aria-label="Verwacht saldo per dag">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart
          data={data}
          margin={{ top: 8, right: 8, bottom: 0, left: 8 }}
        >
          <CartesianGrid stroke="#e9eef1" vertical={false} />
          <XAxis
            dataKey="label"
            tickLine={false}
            axisLine={false}
            fontSize={12}
            minTickGap={24}
          />
          <YAxis
            tickFormatter={axisEuro}
            tickLine={false}
            axisLine={false}
            fontSize={12}
            width={80}
          />
          <Tooltip content={<ChartTooltip />} />
          <ReferenceLine y={0} stroke="#9aa5ad" />
          {threshold !== null && toChartValue(threshold) !== 0 ? (
            <ReferenceLine
              y={toChartValue(threshold)}
              stroke="#d1603d"
              strokeDasharray="4 4"
            />
          ) : null}
          <Area
            type="stepAfter"
            dataKey="value"
            stroke="#1f6f8b"
            fill="#1f6f8b"
            fillOpacity={0.12}
            strokeWidth={2}
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
