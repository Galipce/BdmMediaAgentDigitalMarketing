import { NextResponse, type NextRequest } from "next/server.js";

export function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;

  // Spec 0010 R-1: registration is closed; the old sign-up page leads to sign-in
  if (pathname === "/kayit") {
    return NextResponse.redirect(new URL("/giris", request.url));
  }

  // Allow static assets, API auth endpoints, and the public sign-in page
  if (
    pathname.startsWith("/_next") ||
    pathname.startsWith("/api/auth") ||
    pathname.startsWith("/favicon.ico") ||
    pathname === "/giris"
  ) {
    return NextResponse.next();
  }

  const accessToken = request.cookies.get("access_token")?.value;
  if (!accessToken) {
    const loginUrl = new URL("/giris", request.url);
    return NextResponse.redirect(loginUrl);
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
