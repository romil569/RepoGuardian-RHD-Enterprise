import type { Metadata } from "next";
import { Suspense } from "react";
import { Prototype } from "@/components/prototype/prototype";

export const metadata: Metadata = { title: "Command Deck prototype (sample data)", robots: { index: false } };

export default function Page() {
  return (
    <Suspense>
      <Prototype />
    </Suspense>
  );
}
