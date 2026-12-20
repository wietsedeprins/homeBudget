import { describe, expect, it, vi } from "vitest";

import { forwardToBackend, sameOrigin } from "./proxy";

function upstream(status: number, body: string | null, headers: Record<string, string> = {}) {
  return new Response(body, { status, headers });
}

describe("forwardToBackend", () => {
  it("stuurt pad, query, cookie en body door en enkel toegelaten headers terug", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      upstream(200, '{"ok":true}', {
        "content-type": "application/json",
        "set-cookie": "financeos_session=abc; HttpOnly; SameSite=strict; Path=/",
        server: "uvicorn",
      }),
    );
    const request = new Request("http://127.0.0.1:3000/api/backend/transactions?limit=5", {
      headers: { cookie: "financeos_session=abc", authorization: "Bearer x", "x-evil": "1" },
    });
    const res = await forwardToBackend(request, ["transactions"], "http://backend:8000/", fetchMock);
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toBe("http://backend:8000/transactions?limit=5");
    expect(init.headers.get("cookie")).toBe("financeos_session=abc");
    expect(init.headers.get("authorization")).toBeNull();
    expect(init.headers.get("x-evil")).toBeNull();
    expect(res.status).toBe(200);
    expect(res.headers.get("set-cookie")).toContain("financeos_session=abc");
    expect(res.headers.get("server")).toBeNull();
    await expect(res.json()).resolves.toEqual({ ok: true });
  });

  it("stuurt het MCP-token enkel door voor GET onder /mcp, zonder cookie", async () => {
    const token = "Bearer fos_abcdefghijklmnopqrstuvwxyz012345";
    const send = async (method: string, path: string[], authorization: string) => {
      const fetchMock = vi.fn().mockResolvedValue(upstream(200, "{}"));
      await forwardToBackend(
        new Request(`https://financeos.thuis/api/backend/${path.join("/")}`, {
          method,
          headers: { authorization, cookie: "financeos_session=abc" },
          body: method === "GET" ? undefined : "{}",
        }),
        path,
        "http://backend:8000",
        fetchMock,
      );
      return fetchMock.mock.calls[0][1].headers as Headers;
    };
    const mcp = await send("GET", ["mcp", "balances"], token);
    expect(mcp.get("authorization")).toBe(token);
    expect(mcp.get("cookie")).toBeNull();
    expect((await send("GET", ["transactions"], token)).get("authorization")).toBeNull();
    expect((await send("POST", ["mcp", "balances"], token)).get("authorization")).toBeNull();
    const odd = await send("GET", ["mcp", "balances"], "Basic dXNlcjpwYXNz");
    expect(odd.get("authorization")).toBeNull();
    expect(odd.get("cookie")).toBe("financeos_session=abc");
  });

  it("geeft een download (CSV-export) door met bestandsnaam", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      upstream(200, "\ufeffDatum;Bedrag\r\n", {
        "content-type": "text/csv; charset=utf-8",
        "content-disposition": 'attachment; filename="financeos-verrichtingen.csv"',
        "cache-control": "no-store",
      }),
    );
    const request = new Request("http://127.0.0.1:3000/api/backend/data/export/transactions");
    const res = await forwardToBackend(request, ["data", "export", "transactions"], "http://b:8000", fetchMock);
    expect(res.headers.get("content-disposition")).toContain("financeos-verrichtingen.csv");
    expect(res.headers.get("content-type")).toContain("text/csv");
  });

  it("weigert ongeldige paden en wijzigende verzoeken van een andere oorsprong", async () => {
    const fetchMock = vi.fn();
    const bad = await forwardToBackend(
      new Request("http://127.0.0.1:3000/api/backend/x"),
      ["..", "health"],
      "http://backend:8000",
      fetchMock,
    );
    expect(bad.status).toBe(400);
    const foreign = new Request("http://127.0.0.1:3000/api/backend/budgets", {
      method: "POST",
      headers: { origin: "https://evil.example", host: "127.0.0.1:3000" },
      body: "{}",
    });
    expect((await forwardToBackend(foreign, ["budgets"], "http://b", fetchMock)).status).toBe(403);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("geeft 502 als de backend niet bereikbaar is en geen body bij 204", async () => {
    const down = vi.fn().mockRejectedValue(new TypeError("fetch failed"));
    const req = new Request("http://127.0.0.1:3000/api/backend/accounts");
    expect((await forwardToBackend(req, ["accounts"], "http://b", down)).status).toBe(502);
    const noContent = vi.fn().mockResolvedValue(upstream(204, null));
    const del = new Request("http://127.0.0.1:3000/api/backend/budgets/1", {
      method: "DELETE",
      headers: { origin: "http://127.0.0.1:3000", host: "127.0.0.1:3000" },
    });
    const res = await forwardToBackend(del, ["budgets", "1"], "http://b", noContent);
    expect(res.status).toBe(204);
  });
});

describe("sameOrigin", () => {
  const req = (origin?: string) =>
    new Request("http://localhost:3000/x", {
      method: "POST",
      headers: { host: "localhost:3000", ...(origin ? { origin } : {}) },
    });
  it("aanvaardt dezelfde host of geen Origin", () => {
    expect(sameOrigin(req("http://localhost:3000"))).toBe(true);
    expect(sameOrigin(req())).toBe(true);
    expect(sameOrigin(req("http://localhost:3001"))).toBe(false);
    expect(sameOrigin(req("null"))).toBe(false);
  });
});
