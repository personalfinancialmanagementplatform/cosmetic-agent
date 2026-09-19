import { withSentryConfig } from "@sentry/nextjs/config";

/** @type {import('next').NextConfig} */
const backendApiUrl = process.env.BACKEND_API_URL ?? "http://127.0.0.1:8010";
if (process.env.NODE_ENV === "production" && process.env.NEXT_PUBLIC_TESTING_UNLOCK_ALL === "1") { throw new Error("NEXT_PUBLIC_TESTING_UNLOCK_ALL must be disabled in production"); }const securityHeaders = [{ key: "Content-Security-Policy", value: "object-src 'none'; base-uri 'self'; frame-ancestors 'self'; form-action 'self'" }, { key: "X-Content-Type-Options", value: "nosniff" }, { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" }, { key: "X-Frame-Options", value: "SAMEORIGIN" }, { key: "X-Permitted-Cross-Domain-Policies", value: "none" }, { key: "Permissions-Policy", value: "browsing-topics=(), geolocation=(), payment=(), usb=()" }, { key: "Cross-Origin-Opener-Policy", value: "same-origin-allow-popups" }, { key: "X-XSS-Protection", value: "0" }];
if (process.env.NODE_ENV === "production" && process.env.NEXT_PUBLIC_USE_MOCK === "true") { throw new Error("NEXT_PUBLIC_USE_MOCK must be disabled in production"); }

const nextConfig = {
  reactStrictMode: true, poweredByHeader: false,
  // Keep `next dev` artifacts separate from production `next build` output.
  // Multiple teammates share this checkout, so the two processes must not
  // overwrite the same cache directory.
  distDir:
    process.env.NEXT_DIST_DIR ??
    (process.env.NODE_ENV === "development" ? ".next-dev" : ".next"),
  async headers() { return [{ source: "/:path*", headers: securityHeaders }]; }, async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${backendApiUrl}/api/:path*`
      }
    ];
  }
};

export default withSentryConfig(nextConfig, {
  silent: true,
  webpack: { treeshake: { removeDebugLogging: true } },
});
