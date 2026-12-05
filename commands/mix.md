---
description: Mix the song in this folder — a few questions, then an automatic mix to a premaster
argument-hint: "[wishes for the mix]"
allowed-tools: Bash(reamix status:*), Bash(reamix state:*), Bash(reamix fx:*), Bash(reamix changes:*), Bash(reamix snapshot:*), Bash(reamix analyze:*), Bash(reamix groove:*), Bash(reamix phase:*), Bash(reamix gain:*), Bash(reamix reference:*), Bash(reamix plugins:*), Bash(reamix doctor:*), Bash(reamix prefs:*), Bash(reamix play:*), Bash(reamix stop:*), Bash(reamix --version:*)
---

The user asked to mix the song in this folder. Use the reamix skill and follow its section "The mix":
this request is the start it waits for.

- No project yet (only the tracks' audio files) — build it first by "New song from a multitrack".
- The questions before the mix not answered yet (`docs/CURRENT.md` says `before the mix`, or there are no
  song docs) — run "Before the mix" now; the user's reply to its last message starts the automatic mix.
- Answered already — start the automatic mix right away.
- `docs/CURRENT.md` says `automatic mix — step N done` — go on from the next step.
- `listening rounds` — the mix is done: say so in one line and ask what they don't like, or whether to
  mix it again from scratch.

The user's wishes, if any, count as answers: $ARGUMENTS
