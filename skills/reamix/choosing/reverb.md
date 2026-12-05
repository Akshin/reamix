# Choosing a reverb

Read before adding or choosing a reverb, or setting up the song's reverb returns. The order of choice
stays as in SKILL.md: what is on the track → the user's preferences → this guide → `reamix plugins find`.
This guide gives the kind of reverb, the ranges and the aim; the plugin's card gives the exact controls
and its own starting values.

Evidence marks count articles: "pros 30/73" — 30 of 73 professional mixes that put reverb on this source;
"fixes 33/60" — the same in amateur mixes reworked by an engineer. Pros rarely give numbers: decay,
pre-delay and filter values come from the fixes, mostly from one author. The data leans to pop, rock,
hip-hop and acoustic music; little EDM. Most of this is habit, not law: the user's ear decides.

**Level, the one tested rule:** a return sits about **9 LU below its dry source** (listening tests; too
much reverb was disliked far more than too little). Measure it: `reamix analyze --tracks "Lead Vox,Vox
Plate" --region Chorus` and compare LUFS. Start there, then err dry.

## Archetypes

| archetype | how it behaves | picked for | how to find it | none installed: use instead |
|---|---|---|---|---|
| plate | dense, smooth, bright, builds fast; adds sustain and sheen with little sense of a room | lead vocal (pros 30/73, fixes 33/60), snare, backing vocals, piano, brass | `reamix plugins find reverb plate`; models: `find emt`, `find 140` | ReaVerbate: Room size 55–65, Dampening 20–40, Delay 20–60 ms, Hipass 200–300, Lowpass 8000–10000 |
| room / ambience | short (0.2–1 s), mostly early reflections; blends and adds life without an audible tail | snare (pros 11/22, fixes 21/44), drum kit (fixes 28/46), guitars, the shared "glue" return | `find reverb room`; `find room tight` | ReaVerbate: Room size 30–45, Dampening 50–70, Delay 0–15, Hipass 200–400 |
| hall | large, long, smooth tail; size and grandeur | strings, choirs, backing vocals, ballads, one big section | `find reverb hall`; models: `find lexicon`, `find 224` | ReaVerbate: Room size 80–90, Dampening 40–60, Delay 30–60, Hipass 250, Lowpass 6000 |
| chamber | natural, often darker and warmer than a plate | vocals (a dark, unobtrusive space), strings, kit | `find reverb chamber` | ReaVerbate: Room size 55–70, Dampening 60–80, Lowpass 5000–7000 |
| spring | twangy, gritty, dark, narrow; character and vintage feel, space without a long trail | vocal colour (pros 12/73), guitars, retro styles | `find reverb spring`, `find spring` (few have cards; guitar amp sims often carry one) | no stock imitation: a short mono ReaVerbate (Width 0, Hipass 400, Lowpass 4000) gives the narrow lo-fi part, not the twang |
| algorithmic | any space, adjustable; vintage digital units give the 80s "produced" sound and gated programs | everything; the default unit of most pros | `find reverb algorithmic`; `find 250`; tone: `find reverb lush`, `find reverb dark`, `find reverb bright` | ReaVerbate |
| convolution | sounds exactly like the loaded impulse: real rooms, churches, hardware plates; IRs can be shortened | matching a recorded room, real spaces, short "micro" IRs | `find reverb convolution` | ReaVerb with an IR file the user has: it is silent until one is loaded in its GUI |
| gated / non-linear | dense burst cut off abruptly; size and width without a tail | snare, toms, claps (pros 3, fixes ≈8) | a preset in an algorithmic reverb; no card type | ReaVerbate Room size 70+, then ReaGate keyed from the source (`rx.sidechain`), Hold 100–300 ms |

The archetype is less decisive than for compressors: pros use whatever unit they own on most jobs, and
length, pre-delay, filtering and level matter more. Plate for vocals and room/ambience for drums are the
only clear majorities. Many fixes auditioned several reverbs before one fitted: offer another if the first
does not land. A plugin without a card is found only by its name.

## By situation

**Lead vocal.** Plate first (pros 30/73, fixes 33/60); a short ambience with no tail to glue the vocal
into the track (fixes ≈10); a longer hall or algorithmic for ballads and big choruses; spring or dark
chamber for character. Pros use two or more on the vocal (39/73): typically a short one plus a longer one.
- Start: plate 1–2 s (fixes median ~1.5 s), pre-delay 40–80 ms (fixes median ~50, 18 stated),
  HPF 200–450 Hz on the return, top rolled off at 8–11 kHz if it splashes. Short ambience: 0.2–0.8 s,
  pre-delay 15–25 ms, HPF 600 Hz–1 kHz. Level ~9 LU under the dry.
- Aim: ask — do the words stay in front and clear, with the tail heard mostly in the gaps? Does the
  vocal sit in the track instead of on top of it?
- Trap: tails push the vocal back and blur words (fixes ≈10). Fix with more pre-delay (up to 100–160 ms
  for a long tail), a shorter or brighter reverb, ducking, or a tempo delay instead (Chains). Esses
  splash in bright and spring reverbs: de-ess the feed (`choosing/dynamic-eq.md`, Effect sends). Rap and
  intimate vocals: drier.

**Backing vocals.** Share the lead's reverb with more send (pros often), or one reverb on the backing bus
as an insert (pros 6/26, 15–20% mix).
- Start: same reverb, send 2–4 dB higher than the lead's; or 1–2 s if separate. Aim: ask — do they sit
  just behind the lead and blend as one group? Trap: the same depth as the lead makes them compete;
  more reverb, a little lower and wider sets them back.

**Snare and claps.** Short room or ambience as a dedicated snare return (pros 11/22, fixes 21/44); plate
for size; gated for density and width without a tail (fixes ≈8); a big reverb only for an 80s sound.
- Start: 0.3–1 s, little or no pre-delay, HPF 150–400 Hz (up to 1 kHz for a bright splash).
- Aim: ask — does the snare sit in the kit as one instrument, bigger, without a wash between hits?
- Trap: hats, spill and ghost notes feeding the reverb turn it to mush: gate the send or feed only main
  hits; a tail ringing between hits: shorten or gate the return. Returning the snare reverb into the drum
  bus lets bus compression treat it with the kit (fixes 5).

**Drum kit, overheads, kick.** One shared short room or ambience fed from the whole kit (fixes ≈17,
mostly 0.2–1 s); pros also use a short plate with pre-delay. Room mics, when there are good ones, replace it.
- Start: 0.4–1 s, HPF 180–250 Hz so the kick stays clear, low level: barely noticed.
- Aim: ask — do close mics and samples sound like one kit in one room, livelier but not wetter?
- Kick: dry, or a whisker of the room (pros 4 articles only). Cymbals needing smoothness: a separate
  long hall high-passed at 1.5–2 kHz (1 fix). Trap: low end in the drum reverb clouds kick and bass.

**Bass.** None, or a touch of the drum room so a DI sounds recorded with the kit; HPF the return at
100 Hz or higher. Thin evidence (pros 3, fixes 4); low end tolerates least reverb (tested).

**Electric guitar.** Often dry in rock (pros); otherwise a small room or early reflections (pros 7/21,
fixes 8/15) — liveness without pushing the part back; spring for character (fixes 4/15); plate or hall
for intros, solos, middle eights.
- Start: 0.3–1 s, low level. For width: a short reverb return panned opposite the dry guitar (fixes ≈5),
  checked in mono. Trap: amp sims and printed amps often carry reverb already — listen before adding.

**Acoustic guitar.** Shares the vocal reverb (pros) or a small hall or plate with low cut ~350 Hz for a
rich cloak; a "micro" reverb (20–250 ms, band-limited to ~500 Hz–8 kHz) fills mids and sustain without
audible space (fixes 3). Aim: ask — fuller and longer-ringing while still close?

**Keys and piano.** Plate for sustain with little sense of space (fixes 2); hall to place the piano behind
the singer; its own room if the drum room does not flatter it. HPF ~200 Hz. Evidence thin (pros 8, fixes 10).

**Synths, pads, electronic.** Pros insert a reverb on a sound whose space is part of its character (pros
4/8 insert; fixes 2 in electronic genres); keep it to those few sounds, the rest share the returns
(SKILL.md: two or three). Short IRs widen a narrow synth. Busy, syncopated grooves can stay drier
(partly tested). Evidence thin.

**Strings, brass, choirs.** Hall, church or lush long algorithmic (pros 10); chamber or hall IR with
~15 ms pre-delay on close-miked strings (fixes). Brass gets its own plate, not the vocal's.

**The song's returns.** Two or three shared returns (pros median 3 reverbs per mix, fixes median 2), as
in SKILL.md. The usual set in the fixes: a short neutral ambience for blend (0.2–0.4 s, pre-delay
≤20 ms, band-limited ~250 Hz–5 kHz) + one longer reverb (1.3–3 s, pre-delay 30–70 ms, HPF ~200 Hz,
top rolled off) + a plate for the vocal, with a tempo delay beside them. A dedicated reverb is justified
when one source needs a different space (snare, lead vocal). Reverb on the whole mix: not a habit (2 fixes).

## By problem

| complaint or finding | what fixes it | settings logic |
|---|---|---|
| too dry, sits on top, sounds stuck on | short ambience or early reflections at low level (fixes 88/102 used reverb, 41 a delay) | 0.2–1 s, short pre-delay, band-limited; level just below where it is noticed |
| no depth, too far forward | more send and a slightly lower fader; longer decay; darker return | depth = wet-to-dry ratio: the same reverb at different sends places parts front to back |
| vocal pushed back, words blurred | longer pre-delay, shorter or brighter reverb, ducking, or a tempo delay instead (fixes ≈17 chose delay) | pre-delay 50–160 ms lets the onset through; delay fills less of the gaps |
| too wet, washy, muffled (fixes 29) | shorten, HPF/LPF the returns, pull returns ~2 dB after mute-checking each, automate down in dense sections | fewer, shorter reverbs; long tails only where the arrangement is sparse |
| lacks sustain | compressor first (31/47); plate (sustain without a room), or a tempo delay sent into the reverb | delay into reverb lengthens the tail with less clutter than a longer decay |
| thin | EQ or saturation more often (31 each vs reverb 10); a micro-reverb 20–250 ms or a dense short room | band-limit it; it changes tone, not space |
| narrow | width, modulation, doubling tools first (reverb 15/78); short reverbs panned opposite or widened | check `corr` in `reamix analyze` and listen in mono |
| low end cloudy after effects | HPF on every return (~200 Hz, 200–450 on vocal returns, 100+ on a bass feed); low-mid cut; check in mono | tested rule: lows tolerate least reverb |
| esses spraying in the reverb | de-ess the feed harder than the vocal; darker plate | a de-esser on an automated send sees changing levels: re-check after send moves |
| short reverb makes the vocal phasey | raise pre-delay to 15–25 ms or more | early reflections comb-filter with the dry |
| reverb printed on a recording | not this family: gate, transient tool with sustain down, or a dry take | |
| chorus not bigger than the verse | automate the returns: drier verses, more in choruses, dry just before the chorus | `rx.env_write(return, 'volume', points)` |

## Chains

- **Return tracks** live in the `SENDS` folder at the bottom: use an empty one there (rename it) or
  `rx.track_add("Vox Plate", {after = "SENDS"})`; the reverb on it 100% wet (ReaVerbate, ReaVerb: `Dry`
  at -inf; others: Mix 100%), then `rx.send_add("Lead Vox", "Vox Plate", {vol_db = -15})`. Post-fader
  (mode 0) so rides carry the reverb (sends in pros 85/92, fixes 118/125). Pre-fader (mode 3) only for a
  mic used just as a reverb feed with its fader down.
- **Inserts** when the setting suits one sound only, the reverb is part of the sound (claps, a fake
  double, reverse swells), or on a backing-vocal bus: 5–20% mix (ReaVerbate: Dry +0.0, Wet about −18 dB).
- **Order on the return:** de-esser or EQ trimming the feed → reverb → EQ (HPF, LPF, a mid dip) →
  optional compressor. EQ after the reverb is the usual place (the reverb's own filters, or JS
  sstillwell/hpflpf `HPF`, `LPF`).
- **Delay into reverb** (pros ≈10, fixes ≈20): send the delay return to the reverb; a longer apparent tail
  with less wash. A delay can also act as the pre-delay.
- **Ducking** the reverb under the dry vocal: ReaComp on the return, `rx.sidechain("Lead Vox", "Vox Hall",
  fx)`, 2–6 dB, so the tail blooms between phrases (pros 2, fixes 1; more often done on delays).
- **Drum reverb inside the drum bus** so bus compression breathes it with the kit (fixes 5). Compressing
  or saturating a return is a colour move (pros ≈5), not a default.
- **Stereo:** a narrowed snare ambience reads as part of the kit; a mono reverb in the centre keeps a
  vocal focused (pros 3). Widened returns help a narrow mix but check mono.

## Mistakes to avoid

- Too much and too long: the commonest amateur fault (too-wet 29 fixes); a 2 s hall on pop/rock was
  disliked in tests, and less so the slower the song. Keep pop/rock decays well under 2 s unless sparse.
- Computing decay from BPM: tying decay to tempo was only weakly supported in tests — a starting point
  at most. Pre-delay above 30–40 ms did help on tails; snapping it to a tempo subdivision is optional.
  Short glue ambiences are the exception.
- Unfiltered returns: low end in reverbs muddies kick, bass and low mids; nearly every fix high-passes.
- One reverb on everything when a source needs its own: it hurt a lead vocal's clarity in one fix.
- Reverb as a substitute for density or size the parts lack: it pushes them back (drums got smaller and
  more distant); compression, saturation or arrangement do that job.
- Ignoring a dry brief: some artists want dry records; then delays, short ambience or nothing.
- Adding reverb before the balance and tone are settled (space, step 6 of the mix, comes after tone, step 5): set the returns
  with the whole mix playing, and mute-check each one at the end.
