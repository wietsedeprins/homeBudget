const REQUEST_HEADERS = ["cookie", "content-type", "accept", "x-forwarded-for", "cf-connecting-ip"];
const RESPONSE_HEADERS = ["content-type", "content-disposition", "set-cookie", "cache-control"];
const UNSAFE = new Set(["POST", "PUT", "PATCH", "DELETE"]);
const SEGMENT = /^[A-Za-z0-9_-]+$/;
const MCP_BEARER = /^Bearer fos_[A-Za-z0-9_-]{20,}$/;

/**
 * Het API-token van de MCP-server (Claude op een andere computer) mag enkel mee voor
 * lees-verzoeken onder /mcp; de backend controleert het token zelf. Andere routes krijgen
 * nooit een Authorization-header, en MCP-verzoeken nooit een sessiecookie.
 */
function mcpAuthorization(request: Request, path: string[]): string | null {
  if (request.method !== "GET" || path[0] !== "mcp") return null;
  const value = request.headers.get("authorization");
  return value !== null && MCP_BEARER.test(value) ? value : null;
}

/** Wijzigende verzoeken moeten van deze site komen (CSRF-bescherming bovenop SameSite). */
export function sameOrigin(request: Request): boolean {
  const origin = request.headers.get("origin");
  if (origin === null) return true;
  const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}

export async function forwardToBackend(
  request: Request,
  path: string[],
  backendUrl: string,
  fetchImpl: typeof fetch = fetch,
): Promise<Response> {
  if (!path.every((s) => SEGMENT.test(s))) {
    return Response.json({ detail: "Ongeldig pad." }, { status: 400 });
  }
  if (UNSAFE.has(request.method) && !sameOrigin(request)) {
    return Response.json({ detail: "Oorsprong niet toegestaan." }, { status: 403 });
  }
  const target = new URL(`${backendUrl.replace(/\/+$/, "")}/${path.join("/")}`);
  target.search = new URL(request.url).search;

  const headers = new Headers();
  const authorization = mcpAuthorization(request, path);
  for (const name of REQUEST_HEADERS) {
    if (authorization !== null && name === "cookie") continue;
    const value = request.headers.get(name);
    if (value !== null) headers.set(name, value);
  }
  if (authorization !== null) headers.set("authorization", authorization);
  const hasBody = request.method !== "GET" && request.method !== "HEAD";
  let upstream: Response;
  try {
    upstream = await fetchImpl(target, {
      method: request.method,
      headers,
      body: hasBody ? request.body : undefined,
      // Nodig om een request-body te streamen (uploads).
      ...(hasBody ? { duplex: "half" } : {}),
      cache: "no-store",
      redirect: "manual",
    } as RequestInit);
  } catch {
    return Response.json({ detail: "Backend niet bereikbaar." }, { status: 502 });
  }

  const out = new Headers();
  for (const name of RESPONSE_HEADERS) {
    if (name === "set-cookie") {
      for (const cookie of upstream.headers.getSetCookie()) out.append("set-cookie", cookie);
    } else {
      const value = upstream.headers.get(name);
      if (value !== null) out.set(name, value);
    }
  }
  const body = upstream.status === 204 || upstream.status === 304 ? null : upstream.body;
  return new Response(body, { status: upstream.status, headers: out });
}
