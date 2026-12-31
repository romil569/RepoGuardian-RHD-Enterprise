"use client";

import Link from "next/link";
import { buttonClass, Empty } from "@/components/ui";

export default function NotFound() {
  return <Empty title="This page does not exist" action={<Link href="/" className={buttonClass("primary")}>Go to the overview</Link>}>The address may be from an older version.</Empty>;
}
