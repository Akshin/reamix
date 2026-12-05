---
name: reamix
description: Mixing music in REAPER — a project from a multitrack folder, reading the project state, plugins, parameters, automation through the reamix command. Use when the session is opened in a song folder (it has an .rpp, or the tracks' audio files lie there and a project has to be built from them) or the user talks about mixing, a mix, a multitrack, tracks, plugins or automation in REAPER (in any language).
allowed-tools: Bash(reamix status:*), Bash(reamix state:*), Bash(reamix fx:*), Bash(reamix changes:*), Bash(reamix snapshot:*), Bash(reamix analyze:*), Bash(reamix groove:*), Bash(reamix phase:*), Bash(reamix gain:*), Bash(reamix reference:*), Bash(reamix plugins:*), Bash(reamix doctor:*), Bash(reamix prefs:*), Bash(reamix play:*), Bash(reamix stop:*), Bash(reamix --version:*)
---

# Mixing in REAPER with reamix

You work with a live REAPER project through the `reamix` command. You cannot hear the sound:
the user judges each edit by ear. Your part is precise, reversible actions and remembering
what has already been tried.

**Language.** Talk to the user in the language they write in, and write the song docs this
skill tells you to fill in (`CLAUDE.md`, `docs/`) in that same language.

## Session start

The song folder is the one the session is opened in. The REAPER project lies in it or in
`reaper/` inside it; `reamix` commands work from the song folder in both cases.

At the start of a session the plugin looks at the folder and leaves a `reamix:` note in context: a
multitrack without a project, a song with a project, and whether reamix is set up here. Act on it with
the user's first message, whatever it says, unless they ask for something else: the user expects
opening the folder to be enough.

Not set up (the note says so, or a command answers "reamix is not set up"): follow the plugin's
`commands/setup.md` (two folders above this skill's folder) — one short explanation, one yes — then come
back here and go on without waiting for another message.

0. There is no project yet (no `.rpp` here or in `reaper/`), and the folder holds the tracks'
   audio files — start with the section "New song from a multitrack".
1. `reamix status` — the bridge is alive and the right project is open. If it says "bridge is
   not running", ask the user to open the project in REAPER (the bridge starts by itself) and
   don't go on blind; "reamix is not set up" — setup first (above).
2. Song docs: `CLAUDE.md` is already in context; read `docs/CURRENT.md`.
   No docs — `reamix init`, then fill them in together with the user.
3. `reamix changes` — what the user changed by hand since last time.
4. `reamix state` — the project skeleton.
5. The mixing stage is in `docs/CURRENT.md`: continue from it (section "Mixing stages").

## New song from a multitrack

The user puts the tracks' files into the folder (sometimes in subfolders). From them a project
`reaper/<folder name>.rpp` is built: tracks grouped into folder buses, the files stay where they
are, no plugins.

1. **Inspection:** `reamix multitrack`. A table, one row per file:

   ```
    #  file           length  channels      peak    RMS  crest  audible       low/high %  in Ableton
     5 Song KICK.wav  3:02.4  stereo=mono   -6.5  -20.0   13.5  0:08.0–2:58.1 100/0    DRUMS › audio
   ```

   - `stereo=mono` — both channels are identical: the source is mono.
   - `crest` (peak minus RMS): above 15 — percussive or sparse sounds, below 8 — a steady sound
     (bass, pad, dense guitar).
   - `low/high` — the share of energy below 250 Hz and above 4 kHz: 90/0 — kick or bass, 0/60 —
     hi-hat, cymbals, shaker; the middle — vocals, guitars, keys.
   - `audible` — where in the song the track is present: the intro, only the choruses, the whole song.
   - `in Ableton` — the track's group, if there is an `.als` next to it and the file name matched a track name.
   - The `attention:` block: empty files (they don't go into the layout), different sample rates,
     files shorter than the rest — tell the user about them before building.
2. **Tempo and time signature.** With an `.als` they are in the draft together with the regions.
   Without one the scan measures the tempo from the drum stems (the report's second line):
   - `tempo 124` under `# tempo 124 estimated from the audio (…), confidence NN%` — keep it, don't
     ask; mention it with the tree after the build ("tempo 124, measured from the drums");
   - `tempo ?` — the comment above it says why. "best guess … too low": ask, offering the guess
     ("about 116?"). "a clear beat, but not one steady tempo": the song was played without a click
     or changes tempo, one tempo won't fit the grid — ask for it, or build at the guess and fix the
     grid later. "no steady beat": ask for the tempo and time signature. Don't guess past these: the
     grid depends on the tempo.
   - The time signature is assumed 4/4; ask only if the song may be in 3/4 or 6/8.
   - An `attention:` line "the beats land N ms after/before REAPER's grid lines": tell the user — the
     stems likely don't start on a bar line, so the grid and `reamix groove` are off by N ms; nothing
     was moved. Ask whether to shift the items.
3. **Layout.** The draft is `reaper/.reamix/multitrack/layout.txt` (the path is at the end of
   the inspection). Rewrite it for mixing:

   ```
   tempo 92
   timesig 4/4
   region 0:00.000 0:20.870 Intro
   region 0:20.870 1:02.609 Verse 1

   DRUMS
     Kick <- Song KICK.wav
     Snare <- Song SNARE.wav
   Bass <- Song BASS.wav
   VOCALS
     LEAD
       Lead Vox <- Song new.wav
   SENDS
     Verb Short
     Verb Long
     Delay
   ```

   - A line without `<-` is a folder, a two-space indent is nesting, `Name <- file` is a track.
   - Top-level folders are the mix buses, in this order, only those that exist: DRUMS, PERC,
     BASS, GUITARS, KEYS, SYNTHS, VOCALS, FX. Name them exactly so: each bus has its own color
     in every song and the tracks inside take it (a lone track gets its bus's color by its name).
     Inside them — subgroups, if there are many tracks:
     for drums, the mics of one instrument (KICK: In, Out); for vocals, LEAD, DOUBLES, BACKS,
     ADLIBS. Don't make a folder for a single track; a single bass is a track without a folder.
   - The user's subfolders and the groups from Ableton hint at how they divide the material
     themselves; if they suit mixing, keep them.
   - Name tracks short and clear: what it is and how it differs from its neighbours ("Gtr Rhythm L",
     "Vox Double 2"). The file name does not change.
   - Work out what a file is from its name, and where the name says nothing (`new`, `Audio 12`) —
     from the inspection numbers. Not sure — ask, don't place it at random.
   - Regions are the song's sections: analysis and loop playback rely on them. From an `.als` they
     come with the locator names; check unnamed and numbered names with the user. No `.als` —
     ask whether they want to dictate the sections (the start time of each) or will mark them later.
   - `SENDS` is always last: the return tracks for shared reverbs and delays, lines without a file.
     The draft has three — `Verb Short`, `Verb Long`, `Delay`; keep them unless the user wants
     other returns. They are empty until stage 5 (Space) puts plugins on them.
   - Don't stop to ask about the layout: build right away (step 4) and show the tree afterwards. Ask
     before building only about what you can't work out (a file that could be anything).
4. **Building:** `reamix multitrack --build`. The command writes the project and opens it itself:
   - REAPER is closed — it launches REAPER right away with this project;
   - REAPER is open and the active tab is blank — the project goes into it;
   - another project is in the active tab — the command leaves it alone and says so. Ask the user
     to open a blank tab (File → New project tab) and rerun with `--force`; or the user
     opens the file themselves and you save it: `reamix eval 'reaper.Main_SaveProject(0, false)'`.

   The command saves the opened project right away and says so ("project opened in REAPER and
   saved"). Along the way a `references/` folder appears in the song folder — the user puts
   reference songs there; this folder does not go into the multitrack.
   "the project already exists" — there is an earlier project in `reaper/`, possibly with a mix:
   `--force` only with the user's agreement.

   After the build show the tree in a compact form (buses and their tracks, regions, tempo). If the user
   wants it otherwise, edit the layout and rebuild with `--force` — free while nothing is mixed yet
   (no plugins, no edits in `reamix changes`); once mixing has started, change the structure with
   `rx.folder` and `rx.track_set` in the live project instead.
5. **First analysis — for yourself:** `reamix init` (the song docs go into the song folder),
   then `reamix analyze`. Don't retell the results or list problems: the material is raw and
   unmixed, "problems" are everywhere in it and mean nothing. You need the analysis as a
   starting point, and it goes into the cache. Say in one line that the project is built, opened
   and saved, mention the `references/` folder for references, and go to stage 1 (section
   "Mixing stages"): ask the first question about the vision right away.

## Mixing stages

The song is mixed in stages, in order. The stage number is written in the song's `docs/CURRENT.md`.

| Stage | What is done |
|---|---|
| 0. Setup | project from the files, tempo, layout by buses, regions |
| 1. Vision | style, main instruments, references, texture, what must not be touched |
| 2. Groove | who plays on the grid, who lays back: measuring attacks, decisions per part, shifting tracks |
| 3. Editing | cleanup and alignment → phase → gain staging → balance with headroom → panning → cut filters |
| 4. Tone & dynamics | EQ, compression, saturation, bass with kick, bus processing |
| 5. Space | reverb, delay, width, depth |
| 6. Automation | rides, contrast between sections, accents |
| 7. Check & premaster | reference, mono, premaster with headroom; mastering — if asked |

Rules for all stages:

- **Before a stage — 3 to 5 questions about it, one at a time.** Ask a question — wait for the
  answer — ask the next one, already taking the answer into account. Don't ask a list in one
  message. Order — from the most important to the least. The question topics in a stage's
  description are not a questionnaire: take from them what is still unclear.
- **The next question and its options are built from the previous answers.** What the user has
  already rejected — don't offer again; what they chose — refine. Don't ask a question that a
  previous answer has already answered. Example: after "vocal up front and dry" the next
  question is not "how much reverb" but "completely dry or a short room, so it doesn't stick
  out of the mix".
- **Each question has answer options,** two to four, so the user answers by choosing, not by
  composing. Ask with the multiple-choice question tool (AskUserQuestion), one question per
  call; the user can always type their own answer there instead of an option. No such tool —
  as text, with numbered options. Put the option you recommend first and mark it. Options are
  about this song, each with a short note on what it means for the sound.
  The exception is the open question at the end of stage 1: it has no options.
- **Questions are about this song:** build on the analysis and on what is already written ("Snare
  Add louder than the live snare — intended?"), not on a questionnaire. Don't ask again what is
  written in the song docs. The user skipped a question — decide by default, say how, and adjust as you go.
- **At the end of a stage — a report:** what was done (a few lines), what to listen to and where,
  a question about the verdict. After the verdict: `reamix snapshot "stage N done"`, the number of
  the next stage — into `docs/CURRENT.md`, decisions — into `docs/DECISIONS.md`. A snapshot is a
  return point, and a named one outlives `reamix clean --snapshots`: `rx.restore_track` brings back
  the state of any track from it (the snapshot files are in `.reamix/snapshots/` next to the
  project, `reaper/.reamix/` for a project built from a multitrack; each track there has the `sha`
  of its chunk).
- **Headroom for mastering — always.** Keep master peaks around −6 dBFS (`TP` of the mix in
  `reamix analyze`) from stage 3 to the end. Headroom is made with track and bus levels:
  the master fader stays at zero, there is no limiter on the master.
- **Gain staging — always.** The first plugin on a track is a trim; it brings the sound to the
  plugins' working level (`reamix trim`); each following plugin outputs as much as it
  received (`reamix gain`). How — in stages 3 and 4.
- **Don't run ahead.** Reverb at the editing stage or automation before compression get
  redone later. Do what the user asks out of turn, say which stage it belongs to, and
  return to the current one.
- **The stage is not written down** (the song was started earlier or not through reamix) —
  determine it from the project and the docs, tell the user where the song is and why, and
  continue from there.
- **The stage number and name disagree** ("2. Editing") — the song was started before the
  "Groove" stage existed: trust the name, fix the number, and ask whether a groove measurement
  is needed now.

### 0. Setup

Done when the project is open in REAPER, the tracks are laid out by buses, the tempo is right
and there are regions named after the sections (intro, verse, chorus…). Don't go further without
regions: analysis, loop playback and the questions of the next stages rely on them.

No regions:
- the project is not built yet and there is an `.als` next to it — ask the user to place
  locators in Ableton at the start of each section and save; the build will pick them up itself;
- the project is already in REAPER — ask the user to place markers at the start of each section
  (the M key) and say which is which. Then turn the markers into regions in one edit:
  `reaper.AddProjectMarker2(0, true, start_time, end_time, "Verse 1", -1, 0)`, a section ends
  where the next one starts, the last one at the end of the project; remove the markers afterwards.

Always check unnamed and numbered sections: which is the verse, which is the chorus, which is the intro.

### 1. Vision

A conversation, not edits: the goal is to learn what the mix should be like. Questions — one at
a time, with options. The first four — without them the song gets mixed "somehow":

1. References: one to three songs it should sound like, as files in `references/`. Band
   balance, width and density are checked against them. The user can't name any — help find
   them: ask the genre and artists close in sound, offer a few options to choose from.
2. What matters most in the loudest section: what hits you in the face and what sits behind.
3. Vocal: up front and intelligible, or inside the wall of sound as one more instrument; dry or
   with space.
4. Character and texture: dense and dirty or clean and separated; warm "analog" or
   cold and precise; a squashed "brick" or with dynamics and air.

Example of a question with options — about the vocal: "up front and dry — every word intelligible,
sounds close", "up front, with space — intelligible, but with a reverb tail", "inside the wall
of sound — like one more instrument, the words are not the point". About references: "I'll put
files in `references/`", "I'll name the songs", "help me pick".

Then — based on what you see in the material and what is still unclear:
- whether the tracks are already processed: bounces from a previous mix, stems with effects. How
  much needs doing at all depends on it;
- what must not be touched — sound the user already likes as it is;
- oddities from the inspection and the analysis: identical takes, a section without vocals, a
  track much quieter than the rest — intended?
- what to work with: favourite plugins and ones not to use (`reamix prefs`);
- what the user listens on and whether a loud version is needed besides the premaster.

The last question of the stage is always open: "Tell me about the song in your own words: what
it is about, what mood it has, what should happen to the listener in the chorus, what matters
most in it for you." As an ordinary message, without answer options and without hints. From
the story come the words for the rules of taste and what you didn't think to ask about.

Write the answers into the song's `CLAUDE.md` ("About the song", "Rules of taste") and into
`docs/architecture.md` (roles by section). Run the references through `reamix reference` right away.

**Section plan.** When the vision is clear, propose yourself how the song's sections will differ
from each other: the transitions rest on this. Build on the regions, on which tracks play in
which section (`reamix analyze`), and on the user's story. One row per section:

```
section   width               frequency balance          density and space
Verse 1   narrow, all centred no sub, top subdued        dry, close, vocal alone
Pre       narrows to the end  low end cut a bar before   reverb grows, drums quieter
Chorus 1  wide, doubles       full low end, open top     +1.5 dB, long tail
          at the sides
Verse 2   a bit wider than 1  as Verse 1 + backing layer drier than the chorus
```

- What to set them apart by: width (panning of the doubles, stereo reverb, bus width),
  frequency balance (how much low end and top is open), loudness and density (how many parts,
  how compressed), space (dry and close — wet and far).
- Transition techniques — to choose from, not a rule: "small before big" (a bar before the
  chorus narrow the mix, remove the low end or leave only a reverb tail), an abrupt change without
  preparation, a build-up through the whole previous section, a pause. Offer the one that suits
  this song and this transition, and not the same one for every chorus.
- Strong transitions are not always needed: a hypnotic, even song suits barely noticeable ones.
  What they should be — from the user's story; if unclear — ask.
- The second chorus and the finale are bigger than the first: leave something to add to them.
- Show the plan to the user, adjust it to their words and write it into `docs/architecture.md`
  ("Sections and transitions"). This is the vision, not an edit: it is carried out in stages 3–6 —
  panning and width, bus EQ, space, automation.

### 2. Groove

Who plays on the grid, who lays back, who pushes ahead — and whether that is intended. Done
before editing: shifting a track changes how the attacks and the low end add up, and after
compression, sidechain and automation it would have to be redone along with them.

**Measurement.** `reamix groove --region <the densest section>` — tracks with attacks, offset from
the project grid in milliseconds:

```
groove · 0:48.0–1:20.0 · 120 bpm · grid 1/16 = 125 ms · "+" later than the grid, "−" earlier, ms
              hits     mean   spread    beats      1/8     1/16   attack
  2 Kick        64     +0.4     ±1.1     +0.4        —        —       <1
  3 Snare       32    +11.8     ±3.9    +11.8        —        —        3
  5 Hat        256     +8.0     ±7.5     +0.8     +1.0    +15.0        1  · swing 1/16 56%
  4 Bass        96     -3.5     ±9.0     -4.0     -2.5        —       18  · slow attack: accurate to ±9 ms
fewer than 4 hits, not in the table: 7 Pad, 9 Strings
```

- `mean` — how far the whole part lags ("+") or leads ("−"). This is fixed by shifting the track.
- `spread` — how evenly it is played: two thirds of the hits lie within these limits of their
  place. Shifting does not fix it.
- `beats`, `1/8`, `1/16` — the offset by place in the bar: on the beats, on the offbeat eighths, on
  the offbeat sixteenths. Offbeats that are consistently later are swing, not unevenness; `swing 1/16 56%` —
  where in the pair the weak note sits (50 — straight, 67 — triplet shuffle). A dash — the
  part does not play at this place.
- `attack` — the hit's rise time, ms. Above 10, the "start" of the sound is blurred (bass, synths,
  guitars): trust the numbers with the tolerance from the remark.
- `not locked to the grid` — vocals and free parts: don't read such a row. If most tracks are
  marked so, it was recorded without a click or the project tempo is wrong. Then measure relative
  to the track that plays most often (hi-hat, ride, overheads): `reamix groove --anchor Hat`;
  only hits that coincide in time with the anchor's hits are compared.
- All tracks show the same offset — the files sit off the grid, that is not groove:
  tell the user.
- Shuffle and triplets — `--grid 8t` or `16t`: on a straight grid triplet notes drift to the
  neighbouring lines. A coarser grid — `--grid 8`.
- Hits 15 dB quieter than the strong ones don't count: in live mics that is bleed from the
  neighbouring drums. Parts with quiet notes (snare ghost notes) — `--floor 25`.
- Measure a section, not the whole song: the groove of the verse and of the chorus can differ; compare two sections.
- Every hit (time, offset, place in the bar) is in `.reamix/groove/<run>/report.json`;
  don't pull it into context.

Retell the table to the user in words: who is on the grid, who is behind, who is ahead, who
swings, who is uneven. By ear (guidelines, not law): up to 5 ms is not timing but tone: it
changes how the attacks of the layers add up; 10–25 ms — character, "behind" or "ahead"; above
30–40 ms — a flam, heard as a mistake.

**Questions** — based on what the table showed; the first answer changes the rest. If "tight on
the grid" is chosen — about a snare lagging 12 ms ask "remove it or keep it as played", not
"increase it"; if "laid back" is chosen — "keep 12 ms, increase to 20 or remove". Topics:
- the overall character: tight on the grid, laid back or pushing. Put first what is usual
  for the genre from stage 1;
- each part with a noticeable offset: "The snare is on average 12 ms behind the grid — keep,
  remove or increase?";
- swing: "the hats swing at 56% — intended?";
- bass to kick: together, slightly later, or as played;
- uneven parts (spread above 10 ms): keep them live, or the user tightens them up themselves.

**What is usual for the genre** — where to take options from, not a norm: the reference and the ear decide.

| Genre | Usually |
|---|---|
| Hip-hop, boom bap, neo-soul, lo-fi | snare and clap 10–30 ms late; hats with 54–62% swing or deliberately uneven; kick on the grid |
| House, techno, disco | kick strictly on the grid; the groove is swing of the offbeat sixteenths in hats and percussion, 54–58%; clap 5–15 ms earlier or later than the kick so the attacks don't stick together |
| Trap, pop, EDM | everything on the grid; laying back is a technique on one part, not the overall character |
| Funk, soul, R&B | drums tight, snare slightly behind, bass 5–15 ms after the kick |
| Rock, indie | snare 5–15 ms late — heavier and wider; bass together with the kick |
| Punk, metal, drum and bass | on the grid or 5–10 ms ahead — drive; laying back sounds sluggish |
| Reggae, dub | everything except the hat noticeably behind: 15–30 ms |
| Jazz, swing, blues shuffle | the ride leads — on the grid or slightly ahead; swing 60–67%; measure with the `8t` grid |

**Edit** — shifting the whole track; the items stay in place:

```bash
reamix do "snare 12 ms later" 'rx.track_set("Snare", {offset_ms = 12})'
```

- `offset_ms` is the resulting shift of the track, not an increment: plus — later, minus — earlier, 0 —
  remove. In `reamix state` it shows as `+12ms`.
- One part — one edit: the user compares with `reamix ab --region …` and says
  "keep" or "undo". After the verdict run `reamix groove` again: the mean should
  match the intent.
- **Mics of one source move only together** and by the same amount: Kick In and
  Kick Out, snare top and bottom, DI and amp. Otherwise the phase falls apart.
- **Don't move a live kit one mic at a time:** the snare is heard in the overheads and the room,
  shifting its track gives a flam. You can move the whole kit relative to the other
  instruments; otherwise — only show the numbers.
- For a folder, set the shift on its tracks: it acts on the items of the track itself.
- Don't make a shift under 5 ms: as timing it is not audible.
- Spread and swing are not fixed by shifting — that is editing individual hits. reamix doesn't do it:
  say what the table showed, and the user tightens it up themselves (stretch markers, quantize in REAPER).

**Quick exit.** Everything on the grid (programmed drums, offsets within 2–3 ms) — one
question: keep it straight or liven it up, the option — by genre. A live recording the user
doesn't want touched — show the table, write down the verdict and move on.

The groove character goes into the song's `CLAUDE.md` ("About the song"); into `docs/DECISIONS.md` — what
was shifted, by how much and why, and what was decided not to touch.

### 3. Editing

The technical base, without artistic processing. The order matters: polarity and shifts change
the low-end level in the sum, so balance comes after phase.

1. **Cleanup and alignment.** Empty and identical tracks (a take passed off as a second
   part) — show them to the user. Layered samples — to the live hits. Mics of one source
   (Kick In and Out, bass DI and amp) — by transients: `reamix phase` shows the shift.
2. **Phase.** `reamix phase` on all pairs of tracks of one source; inverted polarity —
   `rx.track_set(track, {phase = true})`, a shift — by moving the items, then check again.
3. **Gain staging.** The plugins' working level is around −18 dBFS average (this is "0 VU",
   analog emulations are calibrated to it), peaks no higher than −6 dBFS. `reamix trim` measures
   each track with audio before plugins and fader and puts a trim with the correction as the
   first plugin:

   ```
   trim · 0:00.0–3:02.4 · average level to -18 dBFS, peaks no higher than -6
     2 Kick      input  -24.1  peak   -8.0  trim +2.0 (by peaks)
     5 Lead Vox  input  -25.3  peak  -14.2  trim +7.3
     7 Pad       input  -18.4  peak   -9.9  trim +0.0
     4 Bass      input   -8.8  peak   -4.9  trim -9.2 · left alone — the trim would change how the plugins after it work: --with-fx
   ```

   - `input` — the average level of the sounding parts (pauses don't count), without frequency weighting:
     a sine with a −18 dBFS peak gives −18. It does not match LUFS from `reamix analyze` — for kick and
     bass LUFS is a few dB lower.
   - `(by peaks)` — it can't be raised to −18 average: the peaks would go above −6. Typical for percussion.
   - A correction under 1 dB — the trim stays at zero: the working level is a zone, not a point.
   - Without a range the whole song is measured: all the peaks are seen. `--region` is faster and lighter on disk;
     the command names a track that is silent in the range — run another range for it.
   - The whole command is one edit: `reamix undo` removes all the trims at once. `--dry-run` — only
     show.
   - If plugins already follow the trim, it will change how compressors and saturation work. The command
     leaves such tracks alone; with the user's agreement — `--with-fx`. If the balance is already set —
     move the fader by the same amount in the opposite direction.
   - Running it again adjusts the existing trim, it doesn't add a second one.
4. **Balance.** Faders only. Start with the loudest section and with the main instrument from
   stage 1, set the rest around it. Headroom is laid down here as well: master peaks
   around −6 dBFS.
5. **Panning** — according to the vision; the low end (kick, bass) in the centre. Don't create
   artificial width here: that is stage 5.
6. **Low-cut filters** — where there is junk below the instrument's useful range
   (see the stem's `bands` in the analysis), not on everything. Don't cut the kick and the bass by default.

The timing of the parts relative to each other was decided at stage 2. Here only mics of one source
and samples to live hits are aligned; don't move the bass to the kick by transients —
their low-end conflict is solved at stage 4 with EQ and sidechain.

### 4. Tone & dynamics

EQ, compression, saturation, bass with kick, bus processing. Work from the loudest
section and the main instrument. The texture from stage 1 chooses the means: warm — saturation
and gentle compression, cold and precise — clean EQs and fast compressors. Touch already
processed tracks minimally. A complaint from the user, here and in stages 5 and 6, goes through
"From a complaint to a fix" below: the cause first, then one move.

Gain staging inside the chain: each plugin outputs the same level it received.
Check — `reamix gain <track> --region <section>` after an edit:

```
levels along the chain · 5 Lead Vox · 0:16.0–0:32.0 · pre-fader, dBFS: average / peak / LUFS and its change at the plugin
  input                 -25.3  peak  -14.2   -26.0 LUFS
  1 Volume Adjustment   -18.0  peak   -6.9   -18.7 LUFS   +7.3  trim
  2 ReaEQ               -16.8  peak   -5.5   -17.5 LUFS   +1.2 !
  3 ReaComp             -19.9  peak   -9.8   -20.6 LUFS   -3.1 !
plugin input is at working level
moved the level by more than 1 dB: 2 ReaEQ, 3 ReaComp
```

- The last column is how much the plugin changed the loudness (LUFS). `!` — more than 1 dB: give
  this amount back with the plugin's output level, in one edit. Compressor — make-up; EQ and
  saturation — Output, Gain or Trim; the plugin has no output level — `JS:utility/volume`
  right after it. Then run `reamix gain` again.
- This also makes a "before and after" comparison fair: otherwise the user picks whichever is louder.
- A track gets louder or quieter in the mix by its fader, not by plugins.
- Before bus processing — `reamix trim <bus>`, after the balance: the sum of the tracks on a bus is
  hotter than each of them. The command takes buses only if you name them.
- Clean digital plugins (ReaEQ, Pro-Q) don't care about the input level; the rule matters for
  everything with a threshold and saturation: compressors, saturation, tape, console and tube emulations.
- Disabled plugins are not in the ladder and are listed on a separate line.

### 5. Space

Reverb, delay, width, depth. Shared spaces — as return tracks in the `SENDS` folder at the
bottom with sends to them (`rx.send_add`), and few of them: two or three reverbs per song and a delay or
two beside them, not a reverb of its own on every track. A project built from a multitrack already has empty returns
there (`Verb Short`, `Verb Long`, `Delay`): put the plugins on them and rename them for what they
became (`Vox Plate`); a return they don't cover goes into the same folder —
`rx.track_add("Vox Delay", {after = "SENDS"})`, it takes the folder's color. How much space and of what kind — from the answers of stage 1, and how the sections
differ in width and depth — from the section plan. After width edits
check mono: `corr` and `width` in the analysis. Why each space is there — in
`docs/architecture.md`.

### 6. Automation

Without it the mix is static; it is what makes the chorus "bigger". Vocal rides (`reamix ride`,
`--vs-mix`), effects on single words and transitions. Done after compression and
space: otherwise the envelopes would have to be drawn again.

This is where the section plan from stage 1 is carried through: bus and send levels by section, width
(`rx.env_write`: panning of the doubles or a plugin's width parameter — `{fx = …, param = …}`),
filters on buses (cutting the lows and highs in the
verse, opening up in the chorus), a dip before the chorus. Check — `reamix analyze --region`
for neighbouring sections: `LUFS`, `width` and `bands` should differ the way the plan says.
The difference is there in the numbers but the transition isn't audible — tell the user and offer to strengthen it.

### 7. Check & premaster

- `reamix reference` — band balance, width and density next to the reference.
- Section plan: the sections differ the way you agreed (`reamix analyze --region`).
- Mono: `corr` of the mix and the stems; name what disappears in mono.
- To the user: listen quietly, on small speakers or a phone, and after a break for the ears.
- The result is a **premaster**: no limiter on the master, peaks around −6 dBFS. The user exports it:
  File → Render, 24 bit or 32 float, no normalization and no dither.
- A loud version for listening, or mastering — only if the user asked. You can do the
  technical part: loudness, limiter, band balance by the reference. Say plainly
  that this step depends on ears and room more than any other, and keep the premaster separately.

## From a complaint to a fix

The user listens and says what bothers them in their own words: "the vocal gets lost in the chorus",
"the kick has no weight". Name the likely cause in one line, then make **one** move, the one an engineer
would try first, and ask the user to listen; add a second only if the first was not enough. Engineers
rescuing amateur mixes (Sound On Sound's Mix Rescue) made about one move per complaint. Two or three at
once (EQ, a rider and the fader for one uneven vocal) hide which one worked and stack side effects.

Before a plugin, check in this order:
1. **The part itself.** Is there anything to boost? A thin or weightless part often lacks the content an EQ
   would lift: a sub layer under the bass or kick, a sample under the snare, a double of the vocal or
   guitar. A crowded section is thinned before it is carved: a part muted or dropped in the verse, chords
   staggered, extra backing parts left out. Parts and arrangement are the user's call: offer, don't do.
2. **Polarity and alignment,** when the source has several mics or a DI and an amp: thin, hollow, weak in
   the low end — `reamix phase` before any EQ, or use the better mic alone.
3. **Level and pan.** A part that sounds right but sits wrong needs the fader, a ride or a pan move.
4. **Processing**, by the table.

| The user hears (kind) | First move | Not as the first move |
|---|---|---|
| jumps out, comes and goes (uneven level) | compressor; a ride for a few phrases | a compressor and a rider together |
| single hits poke out (peaks) | limiter or clipper on the track | another compressor |
| attack too sharp, clicky (too spiky) | transient shaper with less attack, or a fast limiter | EQ |
| no punch | transient shaper or a slow-attack compressor; a drum sample under a weak hit | EQ boosts |
| short, no body or ring (no sustain) | compressor for sustain | reverb |
| boomy, muddy, boxy, nasal | EQ cut; dynamic EQ or multiband if only some notes do it | boosts elsewhere |
| harsh, piercing | EQ cut; dynamic EQ or multiband if only the loud moments | saturation |
| spitty "s" sounds | de-esser | static EQ |
| dull, no air | EQ boost, or saturation/exciter when there is no top to boost | a boost on a dark recording |
| thin | saturation as often as EQ; a double or layer | EQ alone |
| no weight | low shelf, a sub enhancer, or a sub layer | saturation on the bass bus |
| lost, buried | EQ for presence or saturation for density, then the fader | the fader alone |
| two parts fight (masking) | an EQ cut on the less important one; or pan them apart, or one leaves the section | dynamic EQ, EQ and level at once |
| too loud, in your face | its tone first (the band that pokes out), then the level | the fader alone |
| narrow, mono | different signals left and right: a double, a pitch-shifted or delayed copy, chorus, layers panned apart (`choosing/width.md`) | a stereo widener on a mono part |
| too wide, hole in the middle | pan in, or narrow with mid-side | — |
| dry, flat, no depth | reverb or delay on a send (`choosing/reverb.md`, `choosing/delay.md`) | level or width |
| washed out (too wet) | less send, a shorter or filtered reverb, the reverb ducked under the part | EQ on the dry part |
| no energy, static, boring | contrast between sections: parts out in the verse, throws, fills or doubles in the chorus, rides; bus compression for drive | turning things up |
| no character, too clean, polite | saturation, modulation (chorus, tremolo), a delay, parallel compression for attitude | EQ |
| gone on small speakers | saturation to give the low end harmonics, then EQ | more low end |
| noise, hum, clicks between phrases | edits: trimmed silence, fades, a clean copy over a bad spot | a broadband denoiser first |
| other drums in a drum mic (spill) | a gate, edits, or leaning on another mic | EQ |

## Commands

| Command | What it does |
|---|---|
| `reamix multitrack [folder] [--build]` | inspect a multitrack and draft the layout; with `--build` — build the project by the layout |
| `reamix state` | skeleton: tracks, levels, plugins, sends, envelopes, markers (only what differs from the default) |
| `reamix fx <track>` | the track's FX chain |
| `reamix fx <track> <plugin>` | plugin parameters that differ from the defaults: index, name, display value, value 0..1 |
| `reamix fx <track> <plugin> --match substring` / `--all` | parameters by name / all of them |
| `reamix do "<description>" '<lua>'` | edit: one undo block, rolled back on error, snapshots before and after, change list |
| `reamix undo` | undo the last edit (only if it was made through reamix); `--any` — whatever is last in REAPER's history, a change by hand too (Cmd+Z) |
| `reamix redo` | bring back what the last undo took away (Cmd+Shift+Z); while `ab before` is on, the same as `ab after` |
| `reamix ab [before\|after] [--region name]` | toggle the last edit: before / after; with a range — loop it right away |
| `reamix play [--region name \| --range 16-32]` / `reamix stop` | playback; a range plays in a loop. A range is given everywhere in seconds (`16-32`) or minutes (`1:04-1:36`) |
| `reamix eval '<lua>'` | run Lua without an undo block: for reading; edits go through `do` |
| `reamix changes` | what changed since the last snapshot, including by the user's hand: for plugins — which knob and from which display value to which |
| `reamix analyze [--tracks …] [--region name \| --range 16-32] [--fresh]` | render of the mix and stems + metrics; without `--tracks` — top-level tracks |
| `reamix snapshot [label]` | save the full state of the tracks |
| `reamix ride <track> [--region name \| --range 16-32] [--max 4] [--smooth 0.6]` | level the track's loudness with an envelope; prints the spread before and after |
| `reamix ride <track> --vs-mix [--offset 2]` | keep the track at a constant distance from the rest of the mix |
| `reamix trim [tracks] [--region name] [--with-fx] [--dry-run]` | trim as the first plugin: the source to the plugins' working level (−18 dBFS average, peaks up to −6); without tracks — all tracks with audio except folders |
| `reamix gain <track> [--region name \| --range 16-32]` | the track's level at the chain input and after each plugin: which plugin moved the loudness |
| `reamix groove [tracks] [--region name] [--grid 16] [--anchor track] [--floor 15]` | groove: how the tracks' attacks land on the grid, ms — mean, spread, by place in the bar, swing; with `--anchor` — relative to another track's hits |
| `reamix phase <track> <track> [...] [--region name]` | phase between tracks of one source: correlation, shift, low-end loss |
| `reamix reference [file] [--region name \| --range 16-32] [--ref-range 1:02-1:33]` | mix analysis next to a reference: loudness, peaks, stereo, band balance. File — a path or a name from `references/`; without it, the only file there is taken. Without ranges — the latest analysis against the whole file; section against section — a mix range (its analysis must already exist) and `--ref-range` |
| `reamix plugins find <words>` | search the plugin catalog by name, vendor, category and card tags (role, type, color, tone); `*` — used recently; `--inst` — include instruments |
| `reamix plugins card <name>` | a plugin's card: what it is, its main controls, starting points, traps |
| `reamix prefs` | user preferences shared by all songs (`--path` — the file's path) |
| `reamix doctor` | check the environment and the connection to REAPER |
| `reamix clean [--dry-run]` | remove renders and caches from the song's `.reamix` (snapshots and the edit log stay); `reference` then needs a new `analyze` |
| `reamix clean --snapshots [--keep N] [--dry-run]` | remove the snapshots of older edits and the track states only they used; named snapshots, the newest N edits (20) and the latest state stay |
| `reamix clean --all` | both: renders and caches, and the snapshots of older edits |

A track and a plugin are given by number (from 1) or by part of the name; a parameter — by number (from 0) or by part of the
name. An ambiguous name is an error with a list of candidates. Pass code longer than a couple of lines
through `-` (stdin) or `@file`.

## Reading `reamix analyze`

```
5 Vocal Lead  -13.3 LUFS  LRA 9.0  TP -3.3  crest 12.3  corr 1.00  width mono
              bands -103 | -107 | -17 | -23 | -29 | -100 | -36 | -126 | -149
              Verse -13.4 · Chorus -13.3
masking (who is masked by whom, in bands that matter to the masked track; dB — masker's excess):
  2 Kick masked by 4 Bass  44-70 Hz  88% of time  +21 dB  · longest: 0:16.0–0:31.6
warnings:
  mix: true peak +2.1 dBTP — clipping at the output · spots above 0 dBFS: 3, strongest: 1:02.0 (+2.1)
```

- `LUFS` — integrated loudness, `LRA` — loudness range, `TP` — true peak in dBTP,
  `crest` — peak minus RMS (low — over-compressed), `corr` — channel correlation (near 0 — very
  wide, nearly uncorrelated; below −0.2 — out of phase), `width` — the side component relative to the mid, in dB.
- `bands` — RMS in dBFS per band, the bands from the first line of the output.
- The line with regions — loudness by section of the song. "The vocal drowns in the chorus" shows as
  the difference between the vocal and the mix by region: compare their deltas.
- Times in the summary are project time: you can put the cursor there right away (`reamix play --range`).
- Stems are taken after the track's plugins and fader, but before the bus it goes into. Masking
  detection accounts for bus faders, but not for processing and automation on buses.
- Solo does not affect the render: for any render it is lifted and then restored, and the summary
  has a line about it. Mute is part of the mix: muted tracks don't go into the render.
- Analyze the top-level tracks first, then drill into specific ones with
  `--tracks` and `--region`: a stem weighs about 23 MB per minute.
- A repeat with no changes in the project is served from the cache. The full data is in
  `.reamix/analysis/<run>/` (`report.json`, `series.npz`); don't pull it into context.
- The masking thresholds are heuristic: a hint where to listen, not a diagnosis.

## rx.* functions for `do` and `eval`

```lua
rx.track_set(track, {vol_db=, pan=, width=, mute=, solo=, phase=, name=, offset_ms=})   -- offset_ms: time shift of the track, plus is later
rx.fx_add(track, add_name [, pos])      -- add_name: the add column of the catalog
rx.fx_remove(track, fx)   rx.fx_enable(track, fx, on)
rx.trim(track, db)                              -- trim as the first plugin: add it or adjust it
rx.fx_set(track, fx, param, 0.5)                -- normalized 0..1
rx.fx_set(track, fx, param, {fmt = '2.5 kHz'})  -- a number as the plugin displays it (searched for); write the unit as the plugin does: '12 ms', '1.5 s'
rx.fx_set(track, fx, param, {text = 'Low Cut'}) -- a switch option by its name
rx.fx_set(track, fx, param, {raw = x})          -- in the parameter's native units
rx.fx_options(track, fx, param)                 -- switch options: text and value 0..1
rx.track_add(name [, {after = track}])          -- new track
rx.folder(name, {track, ...})                   -- folder: the tracks move under a new parent
rx.bus(name, {track, ...})                      -- bus via sends: the tracks stop going to the master
rx.sidechain(src, dst [, fx])                   -- the src signal to channels 3/4 of track dst for plugin fx
rx.send_add(src, dst, {vol_db=, pan=, mute=, mode=})   -- mode: 0 post-fader, 1 pre-FX, 3 pre-fader
rx.env_write(track, target, points [, {db = true, clear = {t0, t1}, add = true}])   -- add: a correction on top of the curve already drawn
rx.env_read(track, target [, path])     -- with path the points go to a file, the response has a summary
rx.track_info(track)  rx.fx_params(track, fx [, match])  rx.skeleton()  rx.markers()
rx.restore_track(track, path)           -- restore the state from .reamix/chunks/<sha>.rtrack
```

The envelope `target`: `'volume'`, `'pan'`, `'mute'` or `{fx = ..., param = ...}`.
`points` — a list of `{t = sec, v = value, shape?, tension?}` or a path to a TSV file.
What `rx` doesn't have is available directly as `reaper.*` (the ReaScript API without the functions that
start programs). Requests have no `io`, `os.execute`, `require` or `dofile`: files are read and written
by `rx.*` and the CLI.

Example:

```bash
reamix do "boxiness cut and compression on the vocal" '
  local eq = rx.fx_add("Vocal", "VST:ReaEQ (Cockos)")
  rx.fx_set("Vocal", eq.fx, "Freq-Band 2", {fmt = 400})
  rx.fx_set("Vocal", eq.fx, "Gain-Band 2", {fmt = -3})
  return rx.fx_add("Vocal", "VST:ReaComp (Cockos)")'
```

## How to work

- **Apply right away.** In one or two lines say what you are doing and why, do it, ask the user to
  listen. Ask beforehand only about rebuilding the routing, deleting anything and
  changes on the master bus.
- **Help compare.** After an edit play the relevant place: `reamix play --region Chorus`.
  To compare — `reamix ab before --region Chorus`, then `reamix ab after`. While "before" is
  on, edits are blocked: the verdict "keep" — `reamix ab after`, "undo" —
  `reamix undo`. The user can also compare on their own: Cmd+Z and Cmd+Shift+Z (Ctrl+Z and
  Ctrl+Shift+Z on Windows).
- **One edit — one problem.** Otherwise the user won't understand what exactly they heard, and
  an undo will take out too much. Which move — "From a complaint to a fix".
- **Choosing a plugin**, in this order:
  1. what is already on the track;
  2. what the user named for this task in their preferences (`reamix prefs`), and never what they ruled out;
  3. the kind of processor the job needs: before choosing one, read its guide beside this file —
     `choosing/compressor.md`, `choosing/eq.md`, `choosing/dynamic-eq.md` (de-essers, dynamic EQ,
     multiband, resonance suppressors), `choosing/saturation.md`, `choosing/reverb.md`,
     `choosing/delay.md`, `choosing/limiter.md` (limiters, clippers), `choosing/transient.md`
     (transient shapers, gates, drum samples), `choosing/width.md` (width, doubling, modulation).
     A guide says which kind for which source and problem, the ranges, the aim and the traps, from what
     engineers actually do; then search by that kind (`reamix plugins find fet`). Read a guide once per
     session, when its family first comes up;
  4. `reamix plugins find <role> [words]` — the search also matches plugin cards: roles (`comp.vocal`,
     `eq.tone`, `deess`), type (`opto`, `plate`), color and tone (`clean`, `warm`). Pick by the song's
     vision (texture, color from stage 1), the user's recently used plugins (`*`) before others, a plugin
     with a card before one without. Stock REAPER plugins only when nothing installed fits better.
     A line ending "(also Mono)" is one plugin in several channel layouts: on a mono track add the Mono
     one (the same name with Mono for Stereo); they share one card.
  Say in one line which plugin and why ("Pro-C 2: clean, you used it on the last song").
- **Before setting a plugin — its card.** `reamix fx <track> <plugin>` prints the card above the
  parameters: `!` lines are traps — read them every time, they are where a value goes wrong (reversed
  scales, two parameters with one name, auto-gain off); `start` lines are starting points for a first edit,
  then adjust by ear; `sidechain`, `output` and `meters` name the exact parameters for those jobs. A
  parameter given as `Name (#11)` is set by its index. "no card" — read the names with `--all` before
  setting anything, don't guess them. `reamix plugins card <name>` shows a whole card.
- **`fx_set` with `fmt` — in the plugin's units.** A target beyond the edge of the scale is an error that shows the scale
  (`runs from "0.0 ms" to "500 ms"`), not a silent stop at the edge: almost always it is the wrong unit
  (percent instead of dB, seconds instead of milliseconds). A number without a unit is read in the units of
  the scale (12 on a scale in milliseconds is 12 ms, 8 on a scale in kilohertz is 8 kHz); if
  there are two readings, the error asks for a unit — write it as the plugin does: `'12 ms'`, `'1.5 s'`.
  What the parameter actually got shows in the change list after `reamix do`:
  `fx 2 ReaComp: Attack 15.0 ms → 30.0 ms`. Set switches ("Bell", "External Input")
  with `{text = ...}`; if you don't know the option's name, the error or `rx.fx_options`
  shows the list.
- **Read the change list after every edit.** It has everything that moved since the last
  snapshot, not only your edit: a line that isn't yours — the user tweaked something themselves; ask or
  take it into account. Meter lines (`(output)`, loudness readings) are noise: they move during
  playback. Automated parameters don't get into the list.
- **Before working after a break — `reamix changes`**: the user may have turned knobs themselves.
- **"warning: … did not reach the saved plugin state"** — the parameter was written, but the
  plugin did not save it into its state: undo, snapshots and the saved project won't see it.
  Knobs shared by several instances behave like this (VCA groups in Waves NLS).
  Check whether the sound changed (`reamix gain <track>` before and after), and tell the user: such a
  knob is more reliably turned in the plugin window.
- **Sidechain:** `rx.sidechain(src, dst, fx)` does the routing (channels 3/4, pre-fader send).
  On ReaComp, ReaXcomp and ReaGate the detector input is switched on automatically; on other plugins switch on
  the external input yourself — the candidates are in the response (`switch_candidates`), for example
  `rx.fx_set(dst, fx, "Side Chain Input", {text = "Ext"})`. Then check the result with an analysis.
- **Take plugins as VST3** if that format exists (the `add` column in the catalog already is).
- **The volume envelope is absolute.** When it is enabled, REAPER moves the fader level
  into the envelope and sets the fader to 0 dB; after that the fader works as a trim. `env_write` points
  with `db = true` are the resulting level, not an addition to the fader.
- **Parameters by exact name:** in multiband plugins (Pro-Q) the band names share
  a beginning — write `"Band 1 Gain"`, not `"Band 1"`.
- **Riding — after compression and EQ, not instead of them.** `reamix ride` pulls the
  sounding parts to their median loudness, leaves pauses alone, keeps existing automation
  and adds its correction to it. Give a range (`--region`) if the track doesn't play through
  the whole song. The spread before and after is in LU; the user checks by ear.
- **"Drowns in the chorus" is `ride --vs-mix`,** not ordinary riding: it pulls the track
  along with the rest of the mix, not to its own middle. `--offset` moves the whole track forward
  or back.
- **Check phase on tracks of one source** (drum mics, bass DI and amp):
  `reamix phase`. Inverted polarity is fixed with `rx.track_set(track, {phase = true})`, a shift —
  by moving the items; after the edit run the check again.
- **Compare with the reference by balance, not by loudness numbers:** the reference is mastered, the mix
  is not. The "band balance" line is already aligned by the overall level.
- **Compare section with section:** drop with drop, verse with verse — the whole song against the whole
  song averages away what matters to the user. `reamix analyze --region Drop`, then
  `reamix reference --region Drop --ref-range 1:02-1:33`; ask the user where the needed section is
  in the reference.
- **Don't pull heavy data into context:** envelope points and renders go to files, a summary to you.
- **Error "the active project in REAPER is …, but the command was called from …":** don't bypass it with
  `--any-project`; tell the user which tab is active in REAPER.

## Song docs

After each verdict of the user ("keep", "undo") update:
- `docs/CURRENT.md` — open problems and what is waiting to be listened to. Rewrite it, don't append;
  keep it within one screen.
- `docs/DECISIONS.md` — a decision as one entry: date, what was done, why. Always record what was
  rejected ("tried X — it killed the attack, undone").
- `CLAUDE.md` — rules of taste for this song, when the user formulates them.

Don't write down what can be read from REAPER (levels, parameters, chains): it goes stale.
Preferences shared by all songs ("for vocals always use…", "I don't like this plugin") go
into the file whose path `reamix prefs --path` gives.
