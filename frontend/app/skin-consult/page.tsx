import { redirect } from "next/navigation";

/** Keep old bookmarks on the maintained consultation flow. */
export default async function SkinConsultPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const target = new URLSearchParams({ flow: "skin_consult", new: "1", draft: "1" });
  const message = params.message;
  if (typeof message === "string" && message.trim()) {
    target.set("message", message);
  }
  redirect(`/chat?${target.toString()}`);
}
