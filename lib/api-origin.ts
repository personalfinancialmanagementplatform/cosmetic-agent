const trimTrailingSlash = (value: string): string => value.replace(/\/+$/, "");

const fallbackOrigin =
  process.env.NODE_ENV === "production"
    ? "https://api.blinkai.tw"
    : "http://localhost:8011";

/** Single browser-facing API origin for login, OAuth and public API calls. */
export const API_ORIGIN = trimTrailingSlash(
  process.env.NEXT_PUBLIC_API_BASE_URL || fallbackOrigin,
);

/** Server-side origin used only by the same-origin /member-auth proxy. */
export function serverMemberAuthOrigin(): string {
  const developmentServerOrigin = "http://127.0.0.1:8011";
  return trimTrailingSlash(
    process.env.MEMBER_AUTH_API_BASE_URL ||
      (process.env.NODE_ENV === "production"
        ? API_ORIGIN
        : developmentServerOrigin),
  );
}
