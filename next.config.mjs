/** @type {import('next').NextConfig} */
const backendApiUrl = process.env.BACKEND_API_URL ?? "http://127.0.0.1:8010";

const nextConfig = {
  reactStrictMode: true,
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
