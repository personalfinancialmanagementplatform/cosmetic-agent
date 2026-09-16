import {
  NextRequest,
  NextResponse,
} from "next/server";


export function middleware(
  request: NextRequest,
) {
  if (
    request.nextUrl.searchParams.get(
      "flow",
    ) !== "customer_quiz"
  ) {
    return NextResponse.next();
  }

  const destination =
    request.nextUrl.clone();

  destination.pathname =
    "/personality-quiz";

  const mode =
    destination.searchParams.get(
      "mode",
    );

  destination.search = "";

  if (
    mode === "retake"
  ) {
    destination.searchParams.set(
      "mode",
      "retake",
    );
  }

  return NextResponse.redirect(
    destination,
  );
}


export const config = {
  matcher: [
    "/chat",
  ],
};
