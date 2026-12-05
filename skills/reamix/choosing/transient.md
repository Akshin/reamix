# Choosing a transient shaper, gate or drum replacement

Read before adding a transient shaper, gate or expander, or before layering samples on drums. The order
of choice stays as in SKILL.md: what is on the track → the user's preferences → this guide →
`reamix plugins find`. This guide gives the kind of tool, the ranges and the aim; the plugin's card
gives the exact controls and its own starting values.

Evidence marks count articles: "pros 11/64" — 11 of 64 professional mixes that processed this source;
"fixes 21/103" — the same in amateur mixes reworked by an engineer. These are minority tools for pros
(about one kick in four) and common in the fixes, where home-recorded drums are weak or full of spill.
Settings come almost only from the fixes, and over half of those from one engineer: habits, not laws.
The data leans to pop, rock, indie, hip-hop; little EDM.

## Archetypes

| kind | how it behaves | picked for | how to find it | none installed: use instead |
|---|---|---|---|---|
| transient shaper | attack and sustain up or down, the same on loud and quiet hits (no threshold); adds snap without raising the fader | kick and snare attack, kick sustain cut, pick and stick spikes, printed reverb on a hit (pros 24, fixes 45) | `reamix plugins find transient` | JS loser/TransientController: `Attack (%)` ±20–50, `Sustain (%)` −20 to −40 to tighten, trim `Output (dB)` |
| band-limited shaper | the same in one band only | low-end punch without flab, stick noise above ~3 kHz, consonants, pick noise (pros 6, fixes 12) | `find transient multiband`, `find transient fft` | a send (`rx.send_add`) to a new track with ReaEQ band filters and TransientController, blended under the dry |
| gate | silence below the threshold; hold and release set how much tail is left | spill between hits, ringing toms and kicks, noise between phrases (pros 18, fixes 30) | `find gate`; strips: `find gate channel-strip`; `find pro-g` | ReaGate: Attack 0–1 ms, Hold 40–80 ms, Release 100–300 ms, Pre-open ~1 ms |
| expander / limited range | lowers below the threshold by a set number of dB instead of to silence | spill and ring when a full gate sounds chopped — the fixes' default (≈14) | `find expander` | ReaGate with `Dry` at −6 to −12 dB (the range) |
| keyed gate | opens (or ducks) from another track's hits | a room or reverb opening per snare hit, a part locked to the kick, reliable triggering from a clean source (pros 6, fixes 15) | any gate with a side-chain: `find gate` | ReaGate + `rx.sidechain(src, dst, fx)`; ducking: `Invert Wet` `{text = "enabled"}` |
| drum replacement | a sample fired by each hit, layered under or instead of the original | weight, body, punch, consistency; unusable tracks (fixes 42; pros layer samples in ≈14) | by name: `find trigger`; samplers: `find samplomatic --inst`, `find sampler --inst` | JS midi/drumtrigger (`find trigger`, no card) → ReaSamplOmatic5000 on a trigger track (Chains) |

Shaper or gate: a shaper treats every hit alike, so it shortens tails reliably and also sharpens the
bleed in a close mic; a gate decides by level, so it removes spill but misfires on uneven playing.
Compression is the other punch and spike tool: see `choosing/compressor.md`. Brands of shaper sound
different (one fix chained two); if the first does not land, offer another.

## By situation

**Kick.** Shaper first for the sound: more attack (pros ≈8/64, fixes 15/103), sustain cut for a tight
kick (pros 5, fixes 9). Gate for spill (pros 12/64, fixes 15/103). Samples when nothing is there to
shape (fixes 21/103).
- Start: attack +3 to +6 dB (fixes stated +5 to +8 dB), sustain −3 to −6 dB; on a boomy or roomy kick
  sustain down to −9 dB. Gate: Hold ~80 ms, Release ~100–250 ms, range 10–12 dB.
- Aim: ask — does the beater click land on every hit, and does the low end stop before the next one
  without the kick going thin?
- Low-end punch without a woolly tail: shape the low band only (fixes 2; a low EQ boost gave flabby
  rumble). Programmed kicks that all hit alike: a shaper, not a compressor (pros 1).
- Trap: a big attack boost thins the bottom (pros remove it then) and raises peaks — trim the output
  and check `reamix gain`. Removing all bleed can make a kick sound clipped: leave a little.

**Snare.** Shaper adds attack (pros 7/57, all attack up; fixes 13/93); gate for hat and cymbal spill
(pros 8/57, fixes 25/93 — the snare is the most gated source in the fixes); samples for body (fixes
20/93).
- Start: attack +3 dB; sustain + for body and rattle; gate range 6–12 dB, Hipass on the detector
  (ReaGate `Hipass`) so the kick does not open it.
- Aim: ask — does the snare crack as hard as the kick hits, are the ghost notes still there, and is
  the hat quieter between hits without the snare's tail being cut?
- Trap: a gate set above the ghost notes deletes them; a tight gate throughout sounds robotic. Use a
  limited range, automate the threshold or release for fills, or key it from a clean top mic or the
  sample track. Compression raises the hat spill (fixes ≥3): gate after the compressor, or compress less.
  Full-band attack boost can add edge, not punch: boost only below ~200 Hz (fixes 1).

**Toms.** Gate each tom (pros 4/18, fixes 5/31) — full range is accepted here, ringing toms are the
classic case (students gate them most). But with few hits the fixes edit by hand more often (≥5):
silence between hits with short fades. Spill too heavy to gate: replace with samples.
- Start: Attack 0, Hold 50–120 ms, Release 200–800 ms (students' gates; a tom decays slowly).
  Ask: does each fill ring out naturally while the kit is clean between fills?

**Overheads, hats, cymbals.** Do not gate (fixes ≈5: the spill glues a live kit; use EQ instead).
Spiky stick noise: shaper attack down (fixes 5/80), above ~3 kHz if possible.
- Start: JS TransientController `Attack (%)` around −20 to −30. Ask: are the stick clicks softer
  while the cymbals keep their shimmer? Hi-hat close mic full of bleed: sustain cut hard (fixes 1).

**Rooms and drum reverbs.** Keyed gate from snare or kick so the room opens only on hits (pros 3/20,
fixes 3/26): a room burst per snare hit lifts the snare's space without the cymbals. Gate a crushed or
distorted room after the crush so it does not turn into noise (pros 2).
- Aim: ask — is the snare bigger in the room while the cymbals stay where they were?

**Drum bus and loops.** Whole-kit shaping (pros 6/74, fixes 10/97): more attack for thump next to bass
and vocals; sustain cut on long samples; sustain up for a bigger, roomier kit.
- Start: small moves, ±10–20 % or 1–3 dB. Ask: does the kit hit harder (or sound larger) without the
  cymbals getting louder?
- Trap: on a bus every change also moves the overheads. A shaper after parallel or bus compression can
  take back spikes the compressor made (fixes 1).

**Bass.** Rarely (pros 3/91, fixes 4/124): attack down for string snaps and pick spikes; sustain down
to tighten long notes; gate for noise between notes. Keyed gate or ducking from the kick (fixes 3) is
a groove move — see Chains.

**Acoustic and electric guitar.** Acoustic pick noise: shaper attack down (fixes 7/48), automated for
the worst spikes; if full band cannot hold it, split at ~1 kHz (fixes 1). Ask: is the strum smoother
while the bite at 2–3 kHz stays? Electric: attack up for a weak pick (fixes 2); gate amp noise
(pros 1, fixes 1) — it can cut fade-outs, so automate or edit instead.

**Vocals.** Gate or expander for noise, crosstalk, headphone spill (pros 6/99, fixes 3/119), mostly on
backing vocals and ad-libs. Lead vocal: prefer editing or automation (Mistakes). Spitty consonants and
lip noise: a top-band shaper, slight attack down (fixes 5) where a de-esser or EQ would not do.
- Start (expander): ReaGate Attack 5 ms, Hold 50 ms, Release 300 ms, `Dry` −12 dB. Ask: is the noise
  gone in the gaps without the first and last syllables being clipped?

**Weak or unusable drum tracks (replacement).** Layer under the original far more than replace (fixes
≈27 layer vs ≈14 replace). Replace outright only when the track is unusable: glitched, chopped by a
recording gate, flamming, or EQ boosts past 12 dB still do not work.
- Blend: start the sample 10–20 dB under and raise until the missing quality appears (stated blends
  11–50 %). A sample should add what the mic lacks: for body, sustain or room, remove the sample's
  attack (fade-in ~20 ms) so the original keeps the hit (fixes 3).
- Choose the sample with the user: tuned to the drum or the key (fixes 3), several velocity layers,
  ideally hits from the same kit (fixes ≈5). Ask: is it bigger without sounding replaced, also in the
  fills and quiet passages?
- Trap: samples show in fills and soft playing — automate them down there. Check phase and timing:
  `reamix phase <original> <sample track>`, then `rx.track_set(track, {offset_ms = …})` or polarity.

## By problem

| complaint or finding | what fixes it | settings logic |
|---|---|---|
| lacks punch (drums) | shaper (fixes 26/68) or compressor (23/68) equally; samples (14), EQ (17), saturation | attack up, sustain down; low band only if full band adds edge; samples when there is nothing to boost |
| too spiky, pick or stick noise | shaper (21/41), limiter (12), compressor (11), clipper (6) | attack down, band-limited to where the noise is; ~6 dB off brief peaks goes unnoticed |
| spill between hits | gate (22/40 drum spill fixes); hand edits (13), EQ (8), or keep it | range 6–12 dB, Hold/Release to the drum's decay, Pre-open ~1 ms; detector filters; key from a clean source |
| ringing toms or kick, printed reverb on a hit | gate or shaper sustain down (sustain −9 dB on a kick); EQ notches failed (1) | release long enough to avoid chatter |
| thin, no weight, no body (drums) | EQ first (drums thin 12, weight 20); samples when the frequencies are not there (thin 6, weight 5) | layer under, tuned, attack removed if only body is missing |
| lacks sustain | compressor (31/47), delay or reverb; shaper sustain up (4); attack-removed samples (3) | sustain up lifts room and bleed too |
| noise between phrases | hand edits (24/42), EQ, noise reduction; gate (5) | expander with range; full gate only where the gaps are silent |
| part not locked to the kick | keyed gate or ducking from the kick (fixes ≥5) | range 2–6 dB; release ~80 ms covert, 185–300 ms audible pumping |

When it is not this family: boom is EQ (50/60 boom fixes); weight usually comes from EQ or a bass
enhancer; a snare lacking sustain is first a compressor job.

## Chains

- **Gate before or after the compressor:** both are common (before 5, after 7). Before, so compression
  or distortion has no spill and ring to raise; after, to cut what a compressor raised, and always after
  a crush (room limiter, amp sim, noisy compressor; pros 4). On kicks and snares usually first or right
  after EQ.
- **Shaper after compression, limiting or saturation** that flattened the attack (≈5); or first on a
  kick to set its envelope. Gate → shaper on one kick or snare is common (fixes 3): clean, then shape.
- **Parallel shaping:** a send to a track with the shaper (`rx.send_add`) or the plugin's Mix; clip or
  limit the boosted spike on that path (fixes 1). A gated parallel low channel adds kick thud with a
  controlled length (fixes 1).
- **Keyed gate:** `rx.sidechain(src, dst, fx)` (ReaGate switches its input itself). Snare → room or
  reverb return; kick → bass, sub or a riff to lock the groove (fixes 3, all one engineer). Ducking:
  ReaGate `Invert Wet`, or a compressor (compressor.md). A gate on the snare's reverb send feeds it
  only the loud hits, so ghost notes stay dry; on the return it stops the tail between hits (fixes 2).
- **Triggering in REAPER:** a new track (`rx.track_add`) fed from the drum by a pre-fader send
  (`rx.send_add(src, dst, {mode = 3})`), with JS midi/drumtrigger then ReaSamplOmatic5000 (the user
  loads the sample in its window). Set `Open Threshold (dB)` just under the quietest wanted hit and
  `Retrigger Interval (ms)` below the fastest hit spacing; `Original Signal Mix (%)` at its default 0
  keeps only the sample. Check that every hit fires the sample, then `reamix phase`.

## Mistakes to avoid

- Full-range gating that chops: robotic snare, clipped kick, kit balance jumping with the spill
  (≈7 fixes). Use a range of 6–12 dB, automate threshold or release, leave a little bleed.
- Gating cymbals, hats or a live kit whose spill holds the sound together; use EQ or leave it.
- A gate on uneven playing or heavy spill misfires: edit by hand, draw volume automation, or trigger
  samples — with few hits, editing is quicker and cleaner (≥7 fixes).
- A threshold above the ghost notes or the quiet fill: they vanish. Check in a section that has them.
- Big attack boosts: they raise peaks, thin a kick's bottom and change the perceived level. Trim
  output, check `reamix gain`, ride the fader if the part jumps forward.
- Positive sustain on close mics, rooms or overheads: it lifts bleed, room and noise with the tail.
- Samples that duplicate the attack the mic already has (flams), that are untuned, single-velocity or
  too clean for the song, or that stay loud in fills. Supplement, tune, automate.
- Settings stay a starting point: no tested rule exists for gates or transient shapers; the user's ear
  decides.
