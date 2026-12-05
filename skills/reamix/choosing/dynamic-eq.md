# Choosing a de-esser, dynamic EQ, multiband or resonance suppressor

Read before adding a processor that acts on one frequency range only when it gets loud: sibilance,
harshness on some notes, resonances, boomy notes, an uneven low end. Broadband level control is in
`choosing/compressor.md`. The order of choice stays as in SKILL.md: what is on the track → the user's
preferences → this guide → `reamix plugins find`. This guide gives the kind, the ranges and the aim;
the plugin's card gives the exact controls and its own starting values.

Evidence marks count articles: "pros 60/98" — 60 of 98 professional mixes that processed this source;
"fixes 33/117" — the same in amateur mixes reworked by an engineer. The fixes come mostly from one or
two authors, and dynamic EQ and resonance suppressors are small sets (≤28 articles): habits, not laws.

**The first question is always: does the problem come and go?** If it is there all the time, a static
EQ cut is the fix (the fixes used EQ for harshness 62/85, boom 49/60, mud 79/83). The tools below win
when it appears only on some notes, words, hits or sections, and a static cut would thin or dull the
rest (≈29 fixes say so). Then pick by width: esses → de-esser; one resonance → a dynamic EQ band; a
whole range that varies → a multiband band; many moving resonances → a resonance suppressor.

## Archetypes

| kind | how it behaves | picked for | how to find it | none installed: use instead |
|---|---|---|---|---|
| de-esser | compresses the ess band when esses cross the threshold. Split-band cuts only that band (less lisp); wide-band turns the whole voice down on each ess | every vocal (pros 60/98 lead, fixes 33/117), effect feeds; also hats, tambourine, pick and strum noise | `reamix plugins find deess`; models: `find pro-ds`, `find deesser`, `find sibilance` | JS Liteon/deesser (split-band; odd scales, read its card). Wide-band: ReaComp, Hipass on the detector ~5 kHz, Ratio 4–6, Attack ≤1 ms, Release 50–80 ms |
| dynamic EQ | a bell or shelf that moves only past a threshold; narrow and exact; can cut, or boost/expand only on hits or notes; keyed from another track it ducks one band | one resonance on loud notes, proximity-effect lows, booming notes, keyed band ducking | `find eq.dynamic parametric` (Pro-Q), `find eq.dynamic`; keyed: by name, e.g. `find trackspacer`, `find unmask`, `find c6` | ReaXcomp with one band active and its crossovers framing the problem (broad, an octave or more), make-up OFF; or automate a static ReaEQ band with `rx.env_write` |
| resonance suppressor | finds and notches many resonances as they ring, adaptively; smooth; too much makes it dull and lifeless | harshness or fizz that moves too much for fixed bands; last vocal stage; 808s; a bus at a dB | `find eq.dynamic fft` (also lists tone and transient tools: read the roles); `find soothe`, `find gullfoss` | no stock equivalent: ReaFir in Compressor mode with a curve the user draws in its window, or two or three dynamic bands |
| multiband compressor | 2–5 bands split by crossovers, each compressed; broad ranges, too coarse for one resonance | bass lows (fixes 19/124), vocal low mids or upper mids (pros 27/98), HF noise of acoustic and overheads, gentle master density | `find comp.multiband`; models: `find pro-mb`, `find c6` | ReaXcomp (its card: make-up is ON in every band, thresholds start at 0) |

Many plugins do two jobs (Pro-MB, C6 and Pro-Q have dynamic bands; soothe and ReaXcomp de-ess too):
search by the role you need and set the plugin by its card. Pros stack two light de-essers (16)
rather than one heavy one; the kinds rarely compete, they divide the spectrum.

## By situation

**Lead vocal: sibilance.** De-esser, routinely (pros 60/98: Waves DeEsser, Pro-DS, Renaissance; fixes
33/117); split-band first. A second one for another band, or a resonance suppressor after it to catch
what is left.
- Start: band 5–8 kHz (4–5 kHz on darker voices, 8–12 kHz with a bright mic; top-octave esses need a
  second band above 10 kHz). Find it with the plugin's listen/monitor switch, then switch it off.
- Aim: 3–6 dB off the esses only. Ask: are the s and t sounds no longer spitting while the voice
  keeps its air, and is there no lisp? Check the loudest and the softest lines.
- Trap: sibilance is mostly made by compression and top boosts (fixes 18 and 12): de-ess after them
  (pros 26 chains after the compressor, 14 before). Too much lisps (10 fixes): use two lighter ones,
  split-band, a range limit, or turn down the few worst esses by hand.

**Lead vocal: harshness, honk, resonance on some notes.** Dynamic EQ band (fixes ≈6, pros 9/98),
a de-esser tuned to 2–3 kHz (pros ≈5), a multiband band (pros ≈6, fixes ≈6) or soothe (pros 9/98).
- Start: find the frequency by sweeping a narrow boost; dynamic band Q 2–6, range −3 to −10 dB,
  threshold so it acts only on the strident notes (typical spots: 1–1.5 kHz vowels, 2–3 kHz honk,
  3.5–6 kHz edge). Soothe: low Depth, or Mix 10–30%.
- Aim: the loud, belted or chest-voice notes lose their edge; quiet lines stay as they are. Ask: does
  the chorus stop hurting without the verse getting duller?
- Trap: a resonance suppressor at full strength reshapes the voice (pros 1, fixes 2): compare with
  bypass at matched level. Harshness that is there all the time is a static EQ job.

**Lead vocal: tone or lows vary as the singer moves.** Dynamic low shelf ~300 Hz, ≤3 dB, ~50 ms attack
and release (fixes 3), or a multiband low band below 270–750 Hz at a fairly high ratio (fixes ≈5).
- Put it before the main compressor so the swings do not drive it. Ask: do the close and the distant
  phrases sound like the same voice? Not a cure for constant mud: that is a static cut.

**Backing vocals and vocal bus.** De-esser on each voice (esses land in different places) or on the
group (pros 13/64 BV, 10/33 bus); harder than on the lead, because esses stack. Multiband on BV groups
(pros 8/64) for low-mid build-up. Trap: on a stack heavy de-essing lisps; edit or fade the stacked
s, t and f sounds on most layers instead (fixes 2), keeping them on one.

**Effect sends.** De-ess the feed to reverbs and delays, much harder than the dry vocal (pros 5, fixes 8):
bright and long effects spray sibilance, and a lisp is not heard there. Put the de-esser first on the
return. Trap: it is threshold-based; when sends are automated, feed all vocal effects from a heavily
de-essed copy of the vocal at a fixed level (`rx.track_add`, `rx.send_add`) instead.

**Bass.** The clearest non-vocal use (fixes multiband 19/124, dynamic EQ 7/124; pros 10/91).
- Uneven lows: one band below 80–200 Hz (fixes range 70–350), ratio 2–4, 3–7 dB on the loud notes,
  attack ~15 ms, release ~100–150 ms. Single notes booming: a narrow dynamic band on that note
  (Q 2–6.5, up to 5 dB) — crossovers are too wide inside an octave.
- Aim: every note at the same weight, the low ones too. Ask: does the line stay even on big speakers
  and still hold on small ones? Control the lows first, then boost them if wanted.
- String slaps, finger noise: a fast band above 2.5–3 kHz (fixes 4); a low-pass would dull it.
  Kick room: kick-keyed ducking of the bass lows below 60–220 Hz (pros ≈5): see Chains.

**Drums.** Mostly fixes. Stick noise and cymbal spikes in overheads: a band above 3–5 kHz, very fast
attack and release, high ratio, a few dB (fixes 5); automate it off in solos if it bites. Hats too
bright after brightening a dull kit: limit the band above 4 kHz, then lift the top. Kick resonance in
the overheads: a dynamic band ducked from the kick mic (`rx.sidechain`). Weight or snap only on the
hit: an expanding band (100–400 Hz or ~5 kHz, +2–8 dB, keyed by the drum's own high end; fixes ≈6, one
author). A de-esser on hats, loops, tambourine for HF edges (pros 3, fixes 5).

**Guitars.** Acoustic pick and fret noise (fixes ≈8): upper band (above 2–4 kHz) fast, high ratio,
or a de-esser at 5–8 kHz; a transient designer misses fret squeaks. Booming body notes (~165 Hz):
dynamic notches (fixes 3). Electric: harsh strum attack or fizz bursts (HF band, soothe), a dynamic
low-mid cut when fuller licks muddy the mix. Ask: are the noises gone while the strum stays lively?

**Keys, synths, piano.** Thin evidence (≤3 each). Hammer hardness after a bright boost: a band above
3.5 kHz, low ratio, fast. Filter-swept or modulated synths whose spectrum moves: multiband (up to
heavy limiting). Over-prominent highs on synths or strings: soothe, lightly.

**Mix bus and master.** Not a default (pros multiband 8/85 on the mix bus; tested rule: multiband is
not standard). When used: gentle — ratios 1.05–1.4:1, low thresholds, ~1–2 dB per band (fixes ≈8),
or blended at 50%; a resonance suppressor or Gullfoss at a few % (pros 3). Ask before touching the
master (SKILL.md); low end tightened in some sections is the one specific job pros name.

## By problem

| complaint or finding | what fixes it | settings logic |
|---|---|---|
| esses spit, splash in reverbs | de-esser (fixes 39/51), on the vocal and on the effect feed; editing esses, send dips (7); compressor keyed from an EQ'd copy (4) | band on the esses, 3–6 dB; harder on effects and BVs |
| harsh on loud notes only | multiband band (fixes 14/85) or dynamic band (9/85), soothe (4); static EQ when constant (62/85) | narrow band on the edge, threshold for the loud notes; range ≤10 dB |
| boomy or ringing notes | dynamic notch on the note (fixes 4); multiband low band when the whole low end varies (9); static EQ otherwise (49/60) | narrow, slower release on lows (a few hundred ms) |
| low end uneven note to note | multiband low band (fixes ≈11 on bass) or narrow dynamic bands on the fundamentals | 2–4:1, 3–7 dB, moderate times keep the bounce |
| tone changes with mic distance | dynamic low shelf or low band before the compressor (fixes ≈7) | ~50 ms times, ≤3 dB on a shelf |
| pick, fret, stick, slap noise | fast high band or de-esser (fixes ≈17 across bass, drums, acoustic); transient tools for true transients | above 2–5 kHz, very fast, high ratio; automate threshold per section if needed |
| part masks the vocal only while it sings | keyed dynamic EQ or multiband band ducking the clash (pros ≈8, fixes ≈6) | duck 2–4 dB in 1–4 kHz; key from a limited copy of the vocal |
| bright boost brings spikes or esses | a dynamic band that compresses the top on peaks, or a de-esser after the boost | boost, then tame only the peaks |
| dull or thin only between hits | expanding band (fixes ≈6) | boost only when the source sounds |

When it is NOT this family: constant harshness, mud or boom (static EQ); overall level swings
(compressor, rides); one-off loud words (`reamix ride` or clip gain); spill in gaps (gate or edits).

## Chains

- **Vocal order (pros):** EQ and compression → de-esser → multiband → resonance suppressor near the end
  (soothe after the de-esser 6 chains, before 1). A light de-esser first for the worst esses and the
  main one after the compressor is the fixes' variant. De-ess on the bus too if rides follow (rides
  can raise esses).
- **Two stages:** two light de-essers or one per band (pros 16) sound less processed than one heavy.
- **Keyed ducking:** `rx.sidechain(src, dst, fx)`, then switch the plugin's band to the external key
  (card `sidechain` line; per band on Pro-MB and C6). Kick → bass lows; lead vocal → guitars, keys,
  pads, BVs, delays in 1–4 kHz; kick mic → overheads' kick resonance. Key from a hard-limited copy of
  the vocal, or the ducking grows when the vocal gets loud (fixes 1). Full-band ducking:
  `choosing/compressor.md`.
- **Parallel:** rare (3+3). A heavily compressed multiband copy mixed low brings up detail and effects.
- Lookahead and FFT plugins add latency (soothe, Pro-DS, Pro-MB, ReaFir): fine on inserts, but keep
  them off one path of a parallel pair, or check the phase.

## Mistakes to avoid

- Lisping or a dull voice from heavy de-essing (lisp in 10 fixes): split-band, two light stages, a range
  limit, or handle the worst esses by hand. Listen on the softest lines too.
- A resonance suppressor or a stack of dynamic bands left deep: the source loses presence, body and
  identity. Bypass at matched level (`reamix gain`, `reamix ab`); back off until it only smooths peaks.
- A dynamic tool for a constant problem: it then works all the time, like a static cut but less
  predictable. Use EQ.
- Multiband ratios too high: each band pumps on its own (fixes 1 kept 1.2:1); make-up gain ON in a band
  meant to tame it (ReaXcomp's default) can make that band louder.
- Thresholds set once and forgotten: de-essers and keyed bands depend on level — recheck after
  changing the fader, sends, rides or the compressor before them.
- Multiband for one resonance (crossovers too wide) or a dynamic band for a whole range (too narrow):
  match the tool's width to the problem.
- Reaching for multiband on the mix bus by default: the tested rule and the pros say no.
