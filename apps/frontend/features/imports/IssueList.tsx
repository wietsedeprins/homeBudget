import type { ImportIssue } from "@/lib/api";

export function IssueList({ title, issues, kind }: {
  title: string;
  issues: ImportIssue[];
  kind: "error" | "warning";
}) {
  if (issues.length === 0) return null;
  return (
    <div className={`issues issues-${kind}`}>
      <h3>{title}</h3>
      <ul>
        {issues.map((issue, i) => (
          <li key={i}>
            {issue.row !== null ? `Rij ${issue.row}` : "Bestand"}
            {issue.column ? ` (${issue.column})` : ""}: {issue.message}
          </li>
        ))}
      </ul>
    </div>
  );
}
