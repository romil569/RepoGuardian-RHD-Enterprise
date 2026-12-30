import type { Metadata } from "next";
import { Suspense } from "react";
import { IssuesView } from "@/components/repo/issues";

export const metadata: Metadata = { title: "Issues" };

export default function Page() {
  return (
    <Suspense>
      <IssuesView />
    </Suspense>
  );
}
