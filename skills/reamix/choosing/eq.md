# Choosing an EQ

Read before adding or choosing an EQ. The order of choice stays as in SKILL.md: what is on the track →
the user's preferences → this guide → `reamix plugins find`. This guide gives the kind of EQ, the move,
the ranges and the aim; the plugin's card gives the exact controls and its own starting values. Dynamic
EQ, resonance suppressors and de-essing are in `choosing/dynamic-eq.md`.

Evidence marks count articles: "pros 60/84" — 60 of 84 professional mixes that EQ'd this source;
"fixes 22/75" — the same in amateur mixes reworked by an engineer; "students" — median of student mixes.
Frequencies and amounts come mostly from the fixes (pros rarely give numbers). The data leans to pop,
rock, indie, hip-hop and R&B, and the fixes to home recordings (proximity, room boxiness, spill).
With EQ the move matters more than the box: most fixes name no EQ model at all. The user's ear decides.

## Archetypes

| archetype | how it behaves | picked for | how to find it | none installed: use instead |
|---|---|---|---|---|
| parametric (clean digital) | exact, no sound of its own; narrow notches, steep filters, any shape | cleanup, resonances, kick/bass slots, masking cuts (pros 93/100 mixes, fixes 91/136) | `reamix plugins find eq.surgical`; `find pro-q` | ReaEQ: band types are set in its window; `BW-Band 2` in octaves (0.2 narrow, 1–2 broad) |
| console (SSL, API, Neve, Helios) | few broad bands, musical curves, a little colour; pushes hard without sounding wrong | quick tone on drums, guitars, vocals (pros 79/100); API for drum punch, SSL bright and fast, Neve warm | `find eq.tone console`; `find ssl`, `find 1073`, `find 550`, `find helios` | JS sstillwell/rbj1073 (clean, 1073 frequency steps; `Mid Boost/Cut (dB)` acts twice the shown value), colour from JS loser/saturation after it |
| Pultec-style | broad, smooth low lift and silky top; boost and cut at one low setting give a lift with a dip above it | bass and 808 (pros 15/63), kick, vocal air, mix bus; often after the compressor | `find pultec-style`; `find pultec` | ReaEQ: `Gain-Low Shelf` +2…+4 at 60–100 Hz, `Gain-Band 2` −1…−3 at 200–300 Hz wide, `Gain-High Shelf 4` +2 at 10–12 kHz |
| passive / Baxandall | very broad, gentle shelves; hard to make sound bad | mix bus and vocal bus (pros passive 11, Baxandall 3; fixes 6) | `find passive`; `find shelving` | ReaEQ shelves with wide `BW-Low Shelf` / `BW-High Shelf 4`, 1–3 dB |
| air | a shelf set very high (10–40 kHz) that opens the top without edge | mix bus, vocals, keys, overheads (pros 17, fixes 5: thin) | `find eq.tone airy`; `find clariphonic`, `find maag` | ReaEQ `Freq-High Shelf 4` 10–16 kHz, +1…+4. JS loser/Exciter adds gritty harmonics, not clean air |
| filter | high-pass, low-pass, band-pass; colour filters for sweeps | the most common amateur fix: boom (HPF in fixes 40/60), mud (52/83); sweeps for builds and drops | `find eq.filter`; sweep and character filters `find eq.filter colored` | JS sstillwell/hpflpf: `HPF`, `LPF`, 12 dB/oct, set by value. ReaEQ's `Freq-High Pass 5` works only once band 5 is enabled in the window |
| tilt | one knob: brighter or darker around a pivot | a kit, a layer, a whole bus brighter or darker in one move (fixes 3: thin) | `find tilt` | JS Liteon/tilteq: `Tilt (Low/High) (dB)` ±0.5–2; it cuts the other side 4× the boost |

Linear-phase is a mode, not a kind: on a parametric whose card has it (Pro-Q `Processing Mode`), for
multi-mic sources, heavy band-limiting and parallel copies, where phase between paths matters (fixes 4);
it adds latency and pre-rings on transients. Stock fallback: ReaFir in EQ mode (FFT, curve drawn in the
window, ~90 ms latency). Mid-side bands (`find mid-side eq`; Pro-Q `Band 1 Stereo Placement`): HPF on
the Sides to keep lows mono, air on the Sides; no stock equivalent with a card. Graphic (API 560, `find
graphic`): bass and kick punch, thin evidence. Pros often keep two EQs on one track (lead vocal ≈49/84):
a clean one for cuts, a colour one for boosts (stated in 9 articles); many boost with clean EQs too.

## By situation

**Lead vocal.** Parametric for cleanup and notches (pros 60/84), a console (pros 34/84, fixes 26/75)
or Pultec (pros 15/84) for presence and air.
- Start: HPF 80–120 Hz (pros median 100, students 110; up to 200–370 for heavy proximity or a part that
  must cut through a dense track); low-mid cut 200–450 Hz −2…−4 dB if muddy or boxy (fixes 22/75);
  presence +1…+3 dB at 1–5 kHz; air shelf +1…+4 dB at 10–16 kHz (pros 10, fixes 10).
- Aim: ask: is the voice clear and in front, without turning thin, nasal or edgy? Do the esses and
  breaths jump out after the top boost?
- Trap: air and presence lift esses, breaths and spill — a de-esser after (`choosing/dynamic-eq.md`). Find a
  resonance by sweeping a narrow boost, then cut it 3–6 dB (pros go to −12…−18 dB at maximum Q). Cut
  proximity lows and plosives before the compressor; restore top after it.

**Backing vocals.** Higher HPF than the lead (fixes 130–450 Hz, median ~290; pros 100–200), low-mid cut
300–400 Hz; a group EQ is fine. For distance: LPF ~6 kHz or a telephone band (1 kHz–4.5 kHz).
- Aim: ask: do they sit around and behind the lead instead of on top of it?
- Trap: a voice that is full solo is too full in three- or four-part harmony: thin each layer.

**Kick.** Console (pros 24/51, API and SSL) or parametric (pros 27/51); Pultec for the low end (6/51).
- Start: the classic shape (pros ≥10, fixes, students): +3…+6 dB at 50–100 Hz with an HPF at 20–40 Hz
  below it (students 35) — only under a low boost: kick and bass get no low cut by default (SKILL.md);
  −3…−6 dB at 150–400 Hz; +3…+6 dB at 1.5–5 kHz for the click.
- Aim: ask: does it thump and click through the bass and guitars without booming or flapping?
- Trap: a low boost without the low-mid cut beside it goes flabby. A clicky beater in a soft song: LPF
  2–3 kHz or a high shelf −4…−8 dB from 1–2 kHz (fixes 8). Kick and bass: decide who owns the sub and
  cut one where the other peaks (fixes ≥6, pros 3). A higher HPF shortens a long boomy tail.

**Snare and toms.** API on snare by habit (pros 7/45), console or parametric.
- Start: notch pitched rings at 240–900 Hz (fixes 16/44 — the most common snare fix); body +2…+4 dB at
  150–250 Hz (pros go much further); crack +2…+4 at 2–5 kHz; air at 8–12 kHz; HPF 60–110 Hz.
- Aim: ask: fat and cracking, with no ring that clashes with the song's key?
- Trap: the snare's top fights the vocal's presence — LPF 4–6.5 kHz or a cut near 4.5 kHz. Toms: notch
  the ring; cut their top when the overheads already carry it.

**Overheads, room, hats.** Fixes 51 articles, mostly cuts.
- Start: HPF 100–150 Hz on overheads so the close kick owns the lows (students 125; hats 250+); low-mid
  cut 250–550 Hz for boxiness; narrow cuts on harshness at 4–5 and 7–8 kHz; air shelf +2…+4 at 8–14 kHz
  only when dull. Rooms can take drastic EQ and sit low.
- Aim: ask: are the cymbals clear without splash, and does the kit still sound like one kit?
- Trap: everything below ~500 Hz gone makes cymbals shrill. A mix-bus top boost makes cymbals harsh: fix it
  on the overheads, not with less bus top.

**Drum bus.** Console, Pultec or a mastering-style parametric (pros), small moves: subsonic HPF 30–45 Hz,
low lift at 50–100 Hz, top shelf at 6–15 kHz, low-mid dip. Per-drum problems belong on the drums.

**Bass.** Pultec (pros 15/63 — where pros use it most, often after the compressor), parametric (37/63),
console.
- Start: HPF 25–40 Hz only for subsonics or under a low boost (fixes ≥12; higher, 90–300 Hz, when
  another part owns the sub);
  low-mid cut 150–300 Hz −2…−4 dB; upper mids +2…+6 dB at 0.7–3 kHz for audibility; LPF 2–6 kHz on
  hiss, fret noise or fizz (fixes 15).
- Aim: ask: are the notes heard on a phone or small speaker without the low end getting bigger?
- Trap: "can't hear the bass" is rarely fixed with more lows: ≥15 fixes boosted the mids and then lowered
  the fader. Judge in context — a wiry or boxy solo sound is often right in the mix. Saturation is the
  other answer for small speakers (fixes 15).

**Electric guitar.** Console EQ for pros (22/38); the fixes are mostly filters (HPF 31/62).
- Start: HPF 80–250 Hz (students 108; up to 400–500 for a high part in a dense mix); cut 2.5–4 kHz by
  2–4 dB where it masks the vocal (fixes ≥8); bite +2…+3 at 1–4 kHz; LPF 5–8 kHz on fizz.
- Aim: ask: do the guitars stay big and biting while the vocal stays clear in front?
- Trap: layered distorted guitars turn to mush: band-limit each to its own range. Body boosts at
  200–700 Hz suit a lone guitar only.

**Acoustic guitar.** In a busy track only its top is needed: HPF 100–300 Hz plus an air shelf at 7–16 kHz.
Sparse track: keep the body, cut soundhole boom at 100–250 Hz with narrow notches, automated if only some
notes ring (fixes 4). LPF 8–10 kHz on string and pick noise. Ask: does it sparkle without boom or rattle?

**Keys, synths, pads.** HPF where the bass lives (fixes 11/18 synths; pads that only add top can go to
0.4–1 kHz); low-mid cut 200–500 Hz; presence at 1–3 kHz for a featured part; a cut at 2–3 kHz under the
vocal. Automated filter sweeps for builds and drops (pros 3, fixes 5). Evidence thin for piano.

**Reverb and delay returns.** Filter them (tested: returns are EQ'd, HPF ~200 Hz, LPF ~5 kHz; pros 15,
fixes 9); the values per return are in `choosing/reverb.md` and `choosing/delay.md`.

**Mix bus.** Pros run a colour EQ set up early and mix into it (Pultec, passive, air, console, GML):
air shelf +1…+2 dB at 12–20 kHz (pros 9), a 1–2 dB smile, HPF 20–36 Hz. Fixes compare with references
first (`reamix reference`): air +2…+4 dB, low-mid dip −1…−2 dB at 250–350 Hz. Ask the user before
changing the master bus (SKILL.md). Trap: bus brightening made cymbals and acoustics harsh (fixes 3).

**Master.** Too few cases for a rule (pros 6, fixes 13): leave tone to mastering; at most narrow dips on
harshness that only shows in the whole mix.

## By problem

| complaint or finding | what fixes it | settings logic |
|---|---|---|
| boom, rumble, plosive thumps | HPF (fixes 40/60 boom): 20–40 Hz on kick and bass, 80–150 on most others; a ringing low note: narrow cut | raise until the part starts to thin, then back off; 12–24 dB/oct; automate it up for a single plosive |
| mud, woolly, cluttered low mids | HPF on the parts that need no lows plus a low-mid cut on the worst offender (fixes 79/83 used EQ) | no fixed mud frequency (tested): sweep 150–500 Hz on this source; broad, 2–4 dB |
| boxy, honky, nasal, ringing | narrow cut found by sweeping a boost: boxy 200–600 Hz, honk ~1 kHz, nasal 1–1.5 or ~4.5 kHz | cut narrow, boost wide (tested; students: cuts Q 2.4 at −3 dB, boosts Q 1 at +3 dB) |
| harsh, edgy, fizzy | EQ cut at 2–5 or 5–10 kHz (fixes 63/85); only on loud notes: dynamic EQ (11) or multiband (14) — `choosing/dynamic-eq.md`; tape or tube to round the top (15) | one resonance: narrow; broad edge: shelf or LPF |
| sibilance | a de-esser (fixes 39/51), not static EQ — `choosing/dynamic-eq.md` | EQ only for a whistle above 10 kHz (LPF) |
| dull, no air | shelf or air at 8–16 kHz, presence at 2–5 kHz (fixes 57/80); an exciter when there is nothing up there to lift (26) | boost wide; brighten after esses and noise are under control |
| thin, no body | low-mid boost at 150–400 Hz or a low shelf (35/81); saturation for density (31) | "warm" = +3 dB at 200–400 Hz and a slight top cut, not a sub boost (SAFE data) |
| masked, buried | cut the masker where the buried part lives (masking 68/101); presence on the buried part; otherwise level, pan or arrangement | `reamix analyze` lists who masks whom and where; cut the rival 2–4 dB rather than boost the lead |
| lacks weight | low boost at 60–150 Hz with an HPF below it (35/79); sub enhancer (17) | boost the part that should own the lows, thin the others |
| lost on small speakers | 0.5–3 kHz boost on bass or kick (11/30), or saturation (15–18; `choosing/saturation.md`) | the ear hears bass through its harmonics |
| too forward, needs distance | top cut or LPF 5–8 kHz, then reverb | dark reads as far |
| spill, noise, hiss | HPF and LPF around the useful range; LPF automated closed on tails (fixes 14 noise, 12 spill); gates are the other tool | |

Not EQ: lack of character (saturation), lack of depth (reverb, delay), uneven or spiky level
(dynamics), out-of-phase mics (`reamix phase`), wrong notes (edit or retune).

## Chains

- **Order with the compressor.** No settled order (lead vocal pros 23 EQ first, 20 after). Firm points:
  HPF, proximity and plosive cuts before it (pros 4, fixes 7); tone and air after it, to restore top lost
  to compression or de-essing (pros 11). Two EQs — cleanup before, tone after — is the common answer.
- **EQ into saturation** steers how it breaks up (pros 2); EQ after it trims the new fizz.
- **Parallel paths.** EQ on a crushed return: `choosing/compressor.md` (Parallel compression).
  Band-limited copies add only lows (LPF ~100–160 Hz plus a Pultec boost) or only mid body (fixes 4).
- **Group EQ** for shared problems: backing-vocal low mids, guitar group cut for the vocal, drum bus top.
- **Automate EQ instead of more compression** (fixes 41, pros 14): HPF raised for a chorus or a plosive,
  a notch only while a note rings, a presence band ridden by section — `rx.env_write(track, {fx = ...,
  param = ...}, points)`.
- **Level after EQ.** Match the loudness change with the EQ's output (ReaEQ `Global Gain`) and check with
  `reamix gain`: otherwise the louder version wins the comparison. Console and Pultec emulations react to
  input level; clean parametrics do not.

## Mistakes to avoid

- Boosting the buried part when the masker should be cut (≥8 fixes): cutting rivals keeps the mix from
  getting harsh. Masking is EQ's first job (tested).
- Judging EQ solo (≥8 fixes): the right setting often sounds wiry, boxy or thin alone. Listen in the mix.
- A low boost without an HPF below it (subsonics) or without a low-mid cut beside it (flab).
- High-passing everything by rule: the tested rule did not hold and students filter under half their
  tracks. Filter what has useless lows; over-filtering left strings thin and cymbals shrill.
- Brightening that lifts esses, noise and spill (≥5 fixes); bus top boosts that make cymbals harsh.
- A clean digital boost heard as harsh or woolly where a console or Pultec emulation worked (≥3 fixes);
  several fixes tried 3–5 analogue EQs on one boost and found them different — offer another.
- Static EQ on a moving problem (a wah, a resonance on some notes only): automate it or use dynamic EQ.
- Cutting a fixed "mud" frequency on every track (the tested rule failed): find it on each source.
- Holding back boosts on principle: the tested rules "cut more than you boost" and "keep EQ minimal"
  did not hold; big moves are fine when a source needs them — pros boosted kicks and snares by 12–18 dB.
