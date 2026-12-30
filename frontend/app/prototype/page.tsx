import type { Metadata } from "next";
import { Prototype } from "@/components/prototype/prototype";

export const metadata: Metadata = { title: "Command Deck prototype (sample data)", robots: { index: false } };

export default function Page() {
  return <Prototype />;
}
