"use client";

import Link from "next/link";
import { useState } from "react";

import { Empty, ErrorAlert } from "@/components/ui";
import {
  type AppNotification,
  fetchNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  type NotificationList,
  NOTIFICATIONS_CHANGED_EVENT,
  type Severity,
} from "@/lib/api";
import { formatDateTime } from "@/lib/money";
import { useLoad } from "@/lib/useLoad";

const SEVERITY_LABELS: Record<Severity, string> = {
  info: "Info",
  warning: "Let op",
  error: "Fout",
};

export type NotificationsApi = {
  list: (unreadOnly: boolean) => Promise<NotificationList>;
  read: (id: number) => Promise<unknown>;
  readAll: () => Promise<unknown>;
};

const DEFAULT_API: NotificationsApi = {
  list: (unreadOnly) => fetchNotifications(unreadOnly),
  read: markNotificationRead,
  readAll: markAllNotificationsRead,
};

export function NotificationsPage({ api = DEFAULT_API }: { api?: NotificationsApi }) {
  const [unreadOnly, setUnreadOnly] = useState(false);
  const list = useLoad(() => api.list(unreadOnly), String(unreadOnly));
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<unknown>) {
    setError(null);
    try {
      await action();
      list.reload();
      window.dispatchEvent(new Event(NOTIFICATIONS_CHANGED_EVENT));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bijwerken mislukt.");
    }
  }

  const items = list.data?.items ?? [];
  const unread = list.data?.unread ?? 0;
  return (
    <div className="stack">
      <div className="toolbar">
        <label className="inline-check">
          <input
            type="checkbox"
            checked={unreadOnly}
            onChange={(e) => setUnreadOnly(e.target.checked)}
          />{" "}
          Enkel ongelezen
        </label>
        <button
          type="button"
          className="secondary"
          disabled={unread === 0}
          onClick={() => void run(api.readAll)}
        >
          Alles als gelezen markeren
        </button>
      </div>
      <ErrorAlert message={list.error ?? error} />
      <section className="card">
        <h2>{unread === 1 ? "1 ongelezen melding" : `${unread} ongelezen meldingen`}</h2>
        {list.loading && !list.data ? <p role="status">Laden…</p> : null}
        {list.data && items.length === 0 ? (
          <Empty>
            Geen meldingen. FinanceOS meldt hier automatische imports, budgetten, prijswijzigingen,
            maandrapporten en back-ups.
          </Empty>
        ) : (
          <ul className="notification-list" aria-label="Meldingen">
            {items.map((n) => (
              <NotificationRow key={n.id} n={n} onRead={() => void run(() => api.read(n.id))} />
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function NotificationRow({ n, onRead }: { n: AppNotification; onRead: () => void }) {
  return (
    <li className={n.read_at ? undefined : "unread"}>
      <div>
        <span className={`badge badge-${n.severity}`}>{SEVERITY_LABELS[n.severity]}</span>{" "}
        {n.title}
        {n.body ? <p>{n.body}</p> : null}
        <small className="muted">{formatDateTime(n.created_at)}</small>
      </div>
      <div className="actions">
        {n.link ? (
          <Link href={n.link} className="button secondary small">
            Bekijken
          </Link>
        ) : null}
        {n.read_at ? null : (
          <button type="button" className="secondary small" onClick={onRead}>
            Gelezen
          </button>
        )}
      </div>
    </li>
  );
}
