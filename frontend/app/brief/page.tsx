import type { Metadata } from "next";
import { Suspense } from "react";
import { BriefView } from "@/components/repo/brief";

export const metadata: Metadata = { title: "Weekly brief" };

export default function Page() {
  return (
    <Suspense>
      <BriefView />
    </Suspense>
  );
}
