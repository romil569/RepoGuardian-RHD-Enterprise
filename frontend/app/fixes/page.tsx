import type { Metadata } from "next";
import { Suspense } from "react";
import { FixesView } from "@/components/repo/fixes";

export const metadata: Metadata = { title: "Fixes" };

export default function Page() {
  return (
    <Suspense>
      <FixesView />
    </Suspense>
  );
}
