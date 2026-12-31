// Runs Next.js without its usage reports to its maker. RepoGuardian promises that nothing like that leaves the computer.
process.env.NEXT_TELEMETRY_DISABLED = "1";
await import("next/dist/bin/next");
