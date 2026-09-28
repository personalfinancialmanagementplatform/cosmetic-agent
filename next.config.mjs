import { withSentryConfig } from "@sentry/nextjs/config";

/** @type {import("next").NextConfig} */
const backendApiUrl =
  process.env.NODE_ENV === "production"
    ? "https://api.blinkai.tw"
    : (process.env.BACKEND_API_URL ?? "http://127.0.0.1:8010");

if (
  process.env.NODE_ENV === "production" &&
  process.env.NEXT_PUBLIC_TESTING_UNLOCK_ALL === "1"
) {
  throw new Error(
    "NEXT_PUBLIC_TESTING_UNLOCK_ALL must be disabled in production",
  );
}

if (
  process.env.NODE_ENV === "production" &&
  process.env.NEXT_PUBLIC_USE_MOCK === "true"
) {
  throw new Error("NEXT_PUBLIC_USE_MOCK must be disabled in production");
}


const nextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // Keep development and production build artifacts isolated.
  distDir:
    process.env.NEXT_DIST_DIR ??
    (process.env.NODE_ENV === "development" ? ".next-dev" : ".next"),
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${backendApiUrl}/api/:path*`,
      },
    ];
  },
};

export default withSentryConfig(nextConfig, {
  silent: true,
  webpack: { treeshake: { removeDebugLogging: true } },
});
