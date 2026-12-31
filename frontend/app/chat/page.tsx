import type { Metadata } from "next";
import { Suspense } from "react";
import { ChatView } from "@/components/chat/chat-view";

export const metadata: Metadata = { title: "Ask RHD" };

export default function Page() {
  return (
    <Suspense>
      <ChatView />
    </Suspense>
  );
}
