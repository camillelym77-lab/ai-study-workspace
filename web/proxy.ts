import { NextResponse, type NextRequest } from "next/server";

export function proxy(request: NextRequest) {
  const origin = process.env.STUDY_API_ORIGIN ?? "http://127.0.0.1:7861";
  const previewKey = process.env.STUDY_PREVIEW_PROXY_KEY;
  if (process.env.VERCEL === "1" && !previewKey) {
    return NextResponse.json({ detail: "Preview gateway is not configured" }, { status: 503 });
  }
  const target = new URL(request.nextUrl.pathname + request.nextUrl.search, origin);
  const headers = new Headers();
  for (const name of ["accept", "content-type", "cookie", "origin", "idempotency-key"] as const) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  if (previewKey) headers.set("X-Study-Preview-Key", previewKey);
  return NextResponse.rewrite(target, { request: { headers } });
}

export const config = { matcher: "/api/:path*" };
