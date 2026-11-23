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
        source: "/api/briefs",
        destination: `${apiUrl}/api/briefs`,
      },
      {
        source: "/api/briefs/:path*",
        destination: `${apiUrl}/api/briefs/:path*`,
      },
      {
        source: "/api/me/:path*",
        destination: `${apiUrl}/api/me/:path*`,
      },
    ];
  },
};

export default nextConfig;
