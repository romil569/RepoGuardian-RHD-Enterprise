import type { Metadata } from "next";
import { Suspense } from "react";
import { ApprovalsView } from "@/components/repo/approvals";

export const metadata: Metadata = { title: "Approvals" };

export default function Page() {
  return (
    <Suspense>
      <ApprovalsView />
    </Suspense>
  );
}
