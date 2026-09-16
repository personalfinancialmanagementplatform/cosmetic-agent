/** @type {import('next').NextConfig} */
const backendApiUrl = process.env.BACKEND_API_URL ?? "http://127.0.0.1:8010";

const nextConfig = {
  reactStrictMode: true,
  // Keep `next dev` artifacts separate from production `next build` output.
  // Multiple teammates share this checkout, so the two processes must not
  // overwrite the same cache directory.
  distDir:
    process.env.NEXT_DIST_DIR ??
    (process.env.NODE_ENV === "development" ? ".next-dev" : ".next"),
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${backendApiUrl}/api/:path*`
      }
    ];
  }
};

export default nextConfig;
