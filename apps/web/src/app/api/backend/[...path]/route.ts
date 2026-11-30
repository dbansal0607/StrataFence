import { NextRequest } from "next/server";

const RAW_INTERNAL_API_BASE =
  process.env.STRATAFENCE_INTERNAL_API_URL ||
  process.env.NEXT_PUBLIC_API_URL ||
  "http://127.0.0.1:8000";

const INTERNAL_API_BASE = RAW_INTERNAL_API_BASE.startsWith("http://") || RAW_INTERNAL_API_BASE.startsWith("https://")
  ? RAW_INTERNAL_API_BASE
  : `http://${RAW_INTERNAL_API_BASE}`;

async function proxyRequest(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  const { path } = await context.params;
  const search = req.nextUrl.search || "";
  const joined = path.join("/");
  // Root-level probes (/health, /ready) live at API root; everything else under /api/v1
  const upstreamPath =
    joined === "health" || joined === "ready" ? `/${joined}` : `/api/v1/${joined}`;
  const targetUrl = `${INTERNAL_API_BASE.replace(/\/$/, "")}${upstreamPath}${search}`;

  const headers = new Headers();
  const contentType = req.headers.get("content-type");
  if (contentType) headers.set("content-type", contentType);
  const adminToken = req.headers.get("x-stratafence-admin-token");
  if (adminToken) headers.set("x-stratafence-admin-token", adminToken);
  const lastEventId = req.headers.get("last-event-id");
  if (lastEventId) headers.set("last-event-id", lastEventId);

  const method = req.method.toUpperCase();
  const body = method === "GET" || method === "HEAD" ? undefined : await req.text();

  const upstream = await fetch(targetUrl, {
    method,
    headers,
    body,
    cache: "no-store",
  });

  const respHeaders = new Headers();
  const upType = upstream.headers.get("content-type") || "application/json";
  respHeaders.set("content-type", upType);
  if (upType.includes("text/event-stream")) {
    respHeaders.set("cache-control", "no-cache, no-transform");
    respHeaders.set("connection", "keep-alive");
  }

  return new Response(upstream.body, {
    status: upstream.status,
    headers: respHeaders,
  });
}

export async function GET(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  return proxyRequest(req, ctx);
}

export async function POST(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  return proxyRequest(req, ctx);
}

export async function PATCH(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  return proxyRequest(req, ctx);
}
