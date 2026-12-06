import { redirect } from "next/navigation";

/** Old bookmarks enter the maintained product flow; no fabricated catalogue. */
export default async function ProductsPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const target = new URLSearchParams({
    flow: "product_search",
    new: "1",
    draft: "1",
  });
  if (typeof params.message === "string" && params.message.trim()) {
    target.set("message", params.message);
  }
  redirect(`/chat?${target.toString()}`);
}
