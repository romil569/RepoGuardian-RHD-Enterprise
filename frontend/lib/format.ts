/** Server times without a zone are UTC. */
export function toDate(value: string): Date {
  return new Date(/[zZ]|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`);
}

export function ago(value: string | null | undefined): string {
  if (!value) return "never";
  const seconds = Math.round((toDate(value).getTime() - Date.now()) / 1000);
  const units: [Intl.RelativeTimeFormatUnit, number][] = [["year", 31536000], ["month", 2592000], ["week", 604800], ["day", 86400], ["hour", 3600], ["minute", 60]];
  const format = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
  for (const [unit, size] of units) if (Math.abs(seconds) >= size) return format.format(Math.trunc(seconds / size), unit);
  return "just now";
}

export function day(value: string | null | undefined): string {
  return value ? toDate(value).toLocaleDateString("en", { day: "numeric", month: "short", year: "numeric" }) : "unknown";
}

export function dateTime(value: string): string {
  return toDate(value).toLocaleString("en", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

const NAMES: Record<string, string> = {
  // Health dimensions, named so that a higher number is always better.
  BACKLOG: "Issues closed",
  STALENESS: "Issues kept fresh",
  PRIORITY_RISK: "Free of urgent issues",
  DUPLICATE_BURDEN: "Free of duplicates",
  RESPONSE: "Reply speed",
  HYGIENE: "Project files in place",
  PR_FLOW: "Pull requests kept fresh",
  SECURITY_RELATED: "Security",
  URGENT_REVIEW: "Urgent review",
  NEEDS_INFORMATION: "Needs information",
  POSSIBLE_DUPLICATE: "Possible duplicate",
  MAINTAINER_REVIEW: "Maintainer review",
  NORMAL_QUEUE: "Normal queue",
  INSUFFICIENT_DATA: "Not enough data",
  HIGH_ATTENTION: "Not ready",
  READ_ONLY_PUBLIC: "Read-only",
  READ_ONLY_PRIVATE: "Read-only, private",
  WRITE_WITH_APPROVAL: "Writes need your approval",
  CI: "CI"
};

export function words(code: string | null | undefined): string {
  if (!code) return "Unknown";
  const known = NAMES[code.toUpperCase()];
  if (known) return known;
  const text = code.replace(/_/g, " ").toLowerCase();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function count(value: number, one: string, many = `${one}s`): string {
  return `${value.toLocaleString("en")} ${value === 1 ? one : many}`;
}

/** Links from repository data may only open web pages. */
export function safeUrl(url: string | null | undefined): string | undefined {
  return url && /^https?:\/\//i.test(url) ? url : undefined;
}
