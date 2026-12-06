"use client";

import Link from "next/link";
import {
  Suspense,
  useCallback,
  useState,
} from "react";
import {
  useRouter,
  useSearchParams,
} from "next/navigation";

import CustomerQuiz from "@/components/CustomerQuiz";
import {
  PageHeader,
} from "@/components/PageHeader";


function PersonalityQuizContent() {
  const router =
    useRouter();

  const searchParams =
    useSearchParams();

  const [resetDraft] = useState(() => searchParams.get("mode") === "retake");
  const consumeReset = useCallback(() => {
    const url = new URL(window.location.href);
    url.searchParams.delete("mode");
    window.history.replaceState(null, "", url.pathname + url.search + url.hash);
  }, []);

  return (
    <div className="content-wrap personality-quiz-page">
      <PageHeader
        eyebrow="PERSONALITY QUIZ"
        title="消費人格測驗"
      />

      <div className="personality-quiz-toolbar">
        <Link href="/">
          ← 返回首頁
        </Link>
      </div>

      <CustomerQuiz
        onResetConsumed={consumeReset}
        resetDraft={
          resetDraft
        }
        onReturnToProfile={() =>
          router.replace(
            "/profile",
          )
        }
      />

      <style jsx>{`
        .personality-quiz-page {
          padding-bottom: 48px;
        }

        .personality-quiz-page :global(.lace-divider) {
          display: flex;
          align-items: center;
        }

        .personality-quiz-page :global(.lace-divider::before),
        .personality-quiz-page :global(.lace-divider::after) {
          content: "";
          position: static;
          flex: 1;
          border-top: 3px dotted rgba(112, 170, 152, .5);
        }

        .personality-quiz-page :global(.lace-divider span) {
          background: transparent;
        }

        .personality-quiz-page :global(.eyebrow-badge) {
          background: #a98ab6;
        }

        .personality-quiz-page :global(.customer-quiz-card) {
          background: #fcfaff;
        }

        .personality-quiz-page :global(.customer-quiz-option) {
          background: #fff;
        }

        .personality-quiz-page :global(.customer-quiz-option.selected),
        .personality-quiz-page :global(.customer-quiz-result) {
          background: #f0e8f4;
        }

        .personality-quiz-page :global(.customer-quiz-progress-value) {
          background: #a98ab6;
        }

        .personality-quiz-page :global(.customer-quiz-primary-button),
        .personality-quiz-page :global(.customer-quiz-next-button) {
          background: #735481;
        }

        .personality-quiz-toolbar {
          width: min(880px, 100%);
          margin: 0 auto 10px;
        }

        .personality-quiz-toolbar :global(a) {
          display: inline-flex;
          align-items: center;
          min-height: 44px;
          padding: 8px 14px;
          color: #76594d;
          font-size: 16px;
          font-weight: 700;
          text-decoration: none;
          border-radius: 999px;
        }

        .personality-quiz-toolbar :global(a:hover) {
          background: rgba(231, 215, 237, 0.58);
        }
      `}</style>
    </div>
  );
}


export default function PersonalityQuizPage() {
  return (
    <Suspense
      fallback={
        <main className="content-wrap">
          正在載入人格測驗…
        </main>
      }
    >
      <PersonalityQuizContent />
    </Suspense>
  );
}
