/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  async rewrites() {
    const apiUrl = process.env.API_URL || "http://127.0.0.1:8000";
    return [
      {
        source: "/api/auth/:path*",
        destination: `${apiUrl}/api/auth/:path*`,
      },
      {
        source: "/api/me/:path*",
        destination: `${apiUrl}/api/me/:path*`,
      },
      // spec 0010: the member, the organization and its workspaces
      { source: "/api/me", destination: `${apiUrl}/api/me` },
      { source: "/api/org/:path*", destination: `${apiUrl}/api/org/:path*` },
      { source: "/api/workspaces", destination: `${apiUrl}/api/workspaces` },
      { source: "/api/workspaces/:path*", destination: `${apiUrl}/api/workspaces/:path*` },
      // spec 0014: Google's return after the Gmail consent (ADR 0005)
      { source: "/api/oauth/google/callback", destination: `${apiUrl}/api/oauth/google/callback` },
      // spec 0018: Instagram's return after the consent (ADR 0009)
      { source: "/api/oauth/instagram/callback", destination: `${apiUrl}/api/oauth/instagram/callback` },
    ];
  },
};

export default nextConfig;
