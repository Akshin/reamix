---
description: Check reamix — REAPER, the bridge, versions — and get a report for a bug report
allowed-tools: Bash(reamix doctor:*)
---

Run `reamix doctor` and show its whole output to the user in a code block, unchanged: that is
what a bug report needs, and it holds no personal paths.

Then, in the user's language, explain each FAIL line in plain words and what fixes it. Setup
problems (autostart, links of an old install, bridge files) are fixed by `/reamix:setup`. "info"
lines are not problems.
