import { NextRequest } from "next/server";
import { serverMemberAuthOrigin } from "@/lib/api-origin";
import { forwardMemberAuth } from "@/lib/member-auth-proxy";

const API_BASE = serverMemberAuthOrigin();

async function proxyMemberAuth(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const { path: pathParts } = await context.params;
  return forwardMemberAuth(request, pathParts, API_BASE);
}

export const dynamic = "force-dynamic";
export const GET = proxyMemberAuth;
export const POST = proxyMemberAuth;
export const PATCH = proxyMemberAuth;
export const DELETE = proxyMemberAuth;
