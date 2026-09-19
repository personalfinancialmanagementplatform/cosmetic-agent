import { NextRequest, NextResponse } from "next/server";
import { serverMemberAuthOrigin } from "@/lib/api-origin";

const API_BASE = serverMemberAuthOrigin();

async function proxyMemberAuth(
  request: NextRequest,
context: { params: Promise<{ path: string[] }> },
) {
const { path: pathParts } = await context.params; const path = pathParts.join("/");
  const target = new URL(`${API_BASE}/api/auth/${path}`);
  target.search = request.nextUrl.search;

  const headers = new Headers();
  const contentType = request.headers.get("content-type");
  const cookie = request.headers.get("cookie");
  if (contentType) headers.set("content-type", contentType);
  if (cookie) headers.set("cookie", cookie);
  headers.set("x-forwarded-host", request.headers.get("host") ?? "");

  const upstream = await fetch(target, {
    method: request.method,
    headers,
    body: ["GET", "HEAD"].includes(request.method)
      ? undefined
      : await request.arrayBuffer(),
    cache: "no-store",
    redirect: "manual",
  });

  const responseHeaders = new Headers();
  const upstreamContentType = upstream.headers.get("content-type");
  const setCookie = upstream.headers.get("set-cookie");
  if (upstreamContentType) responseHeaders.set("content-type", upstreamContentType);
  if (setCookie) responseHeaders.set("set-cookie", setCookie);

  return new NextResponse(upstream.body, {
    status: upstream.status,
    headers: responseHeaders,
  });
}

export const dynamic = "force-dynamic";
export const GET = proxyMemberAuth;
export const POST = proxyMemberAuth;
export const PATCH = proxyMemberAuth;
export const DELETE = proxyMemberAuth;
