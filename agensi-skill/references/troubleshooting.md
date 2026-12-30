# Troubleshooting

**`python3` is not found.** Use `python`, or `py -3` on Windows. Check that `--version` shows 3.9 or newer.

**"not found, or it is private and this GitHub sign-in cannot see it".** GitHub gives the same answer for both cases. Check the spelling. Then run `gh auth status` to see which account is signed in. An organization that uses single sign-on may need the sign-in authorized for it.

**"GitHub CLI is missing or not signed in".** This appears only with `--auth gh`. Install the GitHub CLI and run `gh auth login`, or drop the option for a public repository.

**Rate limit reached.** Anonymous access allows 60 requests an hour per IP address, shared with everyone behind the same network. A run uses about 10 to 50. Sign in with `gh auth login`, wait for the printed reset time, or use a smaller `--max-requests`.

**"GitHub could not be reached".** Some agents run commands without network access until you allow it. Approve access to `api.github.com`, or run the collect command in your own terminal and let the agent continue from step 2. Behind a corporate proxy, Python uses the system proxy settings.

**Certificate errors with Python on macOS.** Run the `Install Certificates` command that comes with the python.org installer, or sign in with the GitHub CLI, which does not use Python's certificates.

**Issues show as `partial`.** The repository has more open issues than the limit. The most recently updated ones were read. Totals and ratios then come from GitHub search. If search fails too, they are reported as unknown on purpose.

**No duplicates were listed, but you can see some.** The scripts do not decide which issues are duplicates. The agent does, by reading titles and bodies in step 3. Ask it to compare the issues you have in mind.

**The validator says a number is not in the evidence.** The report mentions an issue or PR that was not collected. Rerun `collect.py` with `--issue N` or `--pr N`, run `analyze.py` again, or remove the mention.

**`report.md` exists.** `report.py` will not overwrite your edits. Use `--force` to discard them, or `--out` to write another file.
