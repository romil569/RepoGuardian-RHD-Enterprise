"use client";

import { Button, Empty } from "@/components/ui";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return <Empty title="This page stopped working" action={<Button tone="primary" onClick={reset}>Try again</Button>}>Your data is not affected. If it happens again, the browser console has the details.</Empty>;
}
