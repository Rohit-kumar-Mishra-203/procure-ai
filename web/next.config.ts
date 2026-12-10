import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone", // small production image
  async rewrites() {
    // development: /api/* goes to the FastAPI server, so the login cookie is same-origin.
    // production: Caddy answers /api/* before Next.js sees it.
    const target = process.env.API_INTERNAL_URL ?? "http://127.0.0.1:8000";
    return [{ source: "/api/:path*", destination: `${target}/:path*` }];
  },
};

export default nextConfig;