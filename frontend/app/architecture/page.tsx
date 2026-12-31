import type { Metadata } from "next";
import { Suspense } from "react";
import { CodeView } from "@/components/repo/code";

export const metadata: Metadata = { title: "Code" };

export default function Page() {
  return (
    <Suspense>
      <CodeView />
    </Suspense>
  );
}
