import type { Metadata } from "next";
import { Suspense } from "react";
import { PullRequestsView } from "@/components/repo/pull-requests";

export const metadata: Metadata = { title: "Pull requests" };

export default function Page() {
  return (
    <Suspense>
      <PullRequestsView />
    </Suspense>
  );
}
