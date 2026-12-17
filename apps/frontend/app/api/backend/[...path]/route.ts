/**
 * Doorgeefluik naar de backend: de browser praat enkel met de frontend (zelfde oorsprong),
 * zodat de sessiecookie SameSite=Strict en HttpOnly kan blijven en er geen CORS nodig is.
 * Enkel een beperkte set headers gaat heen en terug.
 */
import { forwardToBackend } from "@/lib/proxy";

export const dynamic = "force-dynamic";

type Ctx = { params: Promise<{ path: string[] }> };

async function handle(request: Request, ctx: Ctx): Promise<Response> {
  const { path } = await ctx.params;
  return forwardToBackend(request, path, process.env.FINANCEOS_BACKEND_URL ?? "http://127.0.0.1:8000");
}

export { handle as GET, handle as POST, handle as PATCH, handle as DELETE };
