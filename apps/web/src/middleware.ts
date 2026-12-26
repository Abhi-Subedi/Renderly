import { NextResponse, type NextRequest } from "next/server";

/**
 * Route guard (Stage 7): protected app routes require the session
 * cookie to exist. The API still validates the session server-side on
 * every request — this middleware is UX routing, not the security check.
 */
const SESSION_COOKIE = "renderly_session";

export function middleware(request: NextRequest) {
  const hasSession = Boolean(request.cookies.get(SESSION_COOKIE));
  if (!hasSession) {
    const loginUrl = new URL("/login", request.url);
    loginUrl.searchParams.set("next", request.nextUrl.pathname);
    return NextResponse.redirect(loginUrl);
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/dashboard/:path*", "/workspace/:path*", "/settings"],
};
