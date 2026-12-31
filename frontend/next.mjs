// Runs Next.js without its usage reports to its maker. RepoGuardian promises that nothing like that leaves the computer.
process.env.NEXT_TELEMETRY_DISABLED = "1";
// Next.js would answer the whole network. Only this computer may open the app, unless an address is given.
if (["dev", "start"].includes(process.argv[2]) && !process.argv.some((word) => /^(-H|--hostname)/.test(word))) process.argv.push("--hostname", "127.0.0.1");
await import("next/dist/bin/next");
