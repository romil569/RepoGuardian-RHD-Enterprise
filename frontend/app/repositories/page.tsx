import type { Metadata } from "next";
import { Suspense } from "react";
import { RepositoriesView } from "@/components/repo/repositories";

export const metadata: Metadata = { title: "Repositories" };

export default function Page() {
  return (
    <Suspense>
      <RepositoriesView />
    </Suspense>
  );
}
