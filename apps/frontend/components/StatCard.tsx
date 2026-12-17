export function StatCard({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <section className="card">
      <h2>{label}</h2>
      <p className="value">{value}</p>
      {hint ? <p className="hint">{hint}</p> : null}
    </section>
  );
}
