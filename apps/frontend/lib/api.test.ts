import { describe, expect, it, vi } from "vitest";

import { fetchBackendState } from "./api";

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("fetchBackendState", () => {
  it("geeft ok met migratierevisie als backend en database gezond zijn", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(200, { status: "ok", database: "ok", migration_revision: "0001" }),
    );
    await expect(fetchBackendState(fetchMock, "http://api")).resolves.toEqual({
      kind: "ok",
      revision: "0001",
    });
    expect(fetchMock).toHaveBeenCalledWith("http://api/health/ready", { cache: "no-store" });
  });

  it("geeft degraded als de database niet bereikbaar is", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(503, { status: "unavailable", database: "unavailable", migration_revision: null }),
    );
    await expect(fetchBackendState(fetchMock, "http://api")).resolves.toEqual({ kind: "degraded" });
  });

  it("geeft offline bij een netwerkfout", async () => {
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    await expect(fetchBackendState(fetchMock, "http://api")).resolves.toEqual({ kind: "offline" });
  });
});

describe("uploadImport", () => {
  it("post het bestand als multipart en geeft de import terug", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(201, { id: 7, status: "completed" }));
    const file = new File(["x"], "kbc.csv");
    const { uploadImport } = await import("./api");
    await expect(uploadImport(file, fetchMock, "http://api")).resolves.toMatchObject({ id: 7 });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("http://api/imports");
    expect(init.method).toBe("POST");
    expect((init.body as FormData).get("file")).toBeInstanceOf(File);
  });

  it("geeft de foutmelding van de server door", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(413, { detail: "Bestand te groot" }));
    const { uploadImport } = await import("./api");
    await expect(uploadImport(new File(["x"], "a.csv"), fetchMock, "http://api")).rejects.toThrow(
      "Bestand te groot",
    );
  });
});
