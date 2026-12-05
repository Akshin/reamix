# Choosing saturation and harmonic enhancers

Read before adding or choosing a saturator, distortion, tape or console emulation, amp sim, exciter,
bass enhancer or sub generator. The order of choice stays as in SKILL.md: what is on the track → the
user's preferences → this guide → `reamix plugins find`. This guide gives the kind, the ranges and
the aim; the plugin's card gives the exact controls and its own starting values.

Evidence marks count articles: "pros 21/52" — 21 of the 52 professional mixes that saturated this
source; "fixes 21/53" — the same in amateur mixes reworked by an engineer; "pros 52/98" — of all pro
mixes that processed the source. Pros rarely give amounts; most numbers come from the fixes, which are
few authors. The data leans to pop, rock, indie, hip-hop and R&B. Saturation always changes level:
judge every edit level-matched (`reamix gain`, then the plugin's output), or the louder one wins.

## Archetypes

| kind | how it behaves | picked for | how to find it | none installed: use instead |
|---|---|---|---|---|
| tape | soft: rounds transients and the top, lifts the lows a little; glue more than audible distortion | mix bus (pros 19/34), drum bus, vocal bus; harsh cymbals or an edgy vocal (fixes) | `reamix plugins find saturation tape`; `find studer`, `find ampex`, `find fatso` | JS loser/Saturation, `Amount (%)` 100, level raised before it (JS utility/volume) until peaks reach −6 to −3 dBFS, trimmed after; ReaEQ high shelf −1 to −2 dB around 10 kHz |
| tube / preamp | denser, thicker, growls when pushed; even harmonics | bass, drums, keys, vocal bus; hard-driven parallel copies (pros 11 parallel) | `find saturation tube`; `find radiator`, `find culture` | as tape, on a send with JS sstillwell/hpflpf LPF ~3 kHz before the saturator (rated "warm"); loser/Saturation is symmetric: odd harmonics only |
| drive (distortion box) | audible grit to heavy crunch; tone filters around the drive; a Mix knob for blends | lead vocal (pros 21/52), bass, drum bus (pros 18/45), synth bass, snare | `find saturation gritty` or `find saturation aggressive`; `find decapitator`, `find devil-loc` | JS schwa/soft_clipper Boost 6–9 dB on a send, filtered with JS sstillwell/hpflpf; JS guitar/distortion (no card: read `--all`) |
| amp sim | amp plus cabinet: a large tone change; the speaker's roll-off hides fizz, finger noise, hiss | guitar DIs (fixes 24/42), bass DIs (fixes 21/53), organ, Rhodes, clav | `find amp-sim`; `find cab` | JS guitar/amp-model (no card, needs a cab impulse); or drive followed by JS sstillwell/hpflpf HPF ~80 Hz, LPF 4–5 kHz as a speaker |
| console / transformer | barely audible density, level-dependent; "analogue" for in-the-box mixes | beat or mix bus, key tracks, kick, 808 | `find saturation console`, `find saturation transformer`, `find preamp`; `find 1073`, `find redd` | JS loser/Saturation at working level adds almost nothing; skip rather than fake it |
| exciter | adds new upper harmonics above a set frequency: presence and air where EQ has nothing to lift | dull snare, kit, acoustic (fixes 23 of 26 dull fixes done by saturation); vocal and mix-bus sheen (pros) | `find exciter bright`; `find aphex`, `find vitamin` | JS loser/Exciter: Frequency (Hz) 3–5 kHz, Harmonics (%) ~30, Mix Back (dB) −24 to −18 |
| lofi | band-limited, crushed, radio or vintage | a section or one moment on vocal, snare, keys; darker, dirtier rooms and hats | `find lofi heavy`, or `find lofi`; Decapitator's lofi start line | JS sstillwell/hpflpf HPF 400–600 Hz, LPF 3–4 kHz, then JS schwa/soft_clipper |
| multiband | saturation only in the bands you choose | bass (honky, small speakers), vocal mid-range, drums | `find saturation multiband`; `find saturn` | band-limited parallel (Chains) |
| bass harmonics | harmonics of the lows, so the bass is heard where its fundamental is not | bass and 808 (pros 22), kick; small speakers and high-neck notes (fixes) | `find rbass`, `find maxxbass` | band-limited parallel drive on the bass; JS sstillwell/hugebooty (no card) |
| sub generator | an octave below, or a sine under each hit | kick or bass with no real sub (fixes 11 of the lacks-weight saturation fixes) | by name: `find kicker` (JS loser/50HzKicker, no card), `find octave` | a sine or triangle synth playing the bass line, low-passed (preferred over a generator in 2 fixes) |

Pros lean on drive boxes and tape (drive 52, tape 50 of 91 mixes); the fixes on amp sims (45/110) and
exciters (29/110). SAFE tone words: "warm" = soft knee, symmetric, highs rolled off before the
drive (~3 kHz); "crunchy" = hard knee, full band; "fuzzy" = more drive; "gritty" = asymmetric.
A plugin without a card is found only by its name, so search by model too.

## By situation

**Lead vocal.** Pros saturate it in 52/98 mixes: drive (21/52), tape (13/52), exciter (9/52), tube,
lofi; often on a parallel or send path (20/52). Fixes (33/117): exciter, drive, tube or transformer.
- Start: insert — tape or tube at low drive (one pro: about 30–40 %); parallel — drive hard on a
  send, return high-passed and EQ'd to the useful upper mids, blended until just felt.
- Aim: ask whether the vocal stays forward in the dense sections without being louder, and whether
  the grit is felt rather than heard. A drive level automated up in dense sections works (pros, fixes).
- Trap: distortion and exciters lift sibilance and 3–8 kHz harshness: de-ess, cut on the source.
  Plain distortion makes a vocal fuzzy (prefer tube, tape or a filtered parallel); distorting the dry
  vocal smears the lyrics — distort a slapback or the parallel return instead.

**Backing vocals, vocal bus.** Pros 23/79: tape or console on the vocal bus as a standing colour,
drive or lofi to make a choir or ad-libs sound gritty or sampled. Start subtle on the bus. When
groups mask each other, a different colour per group (1 fix) separates them.

**Bass, synth bass, 808.** Pros saturate bass in 38/69 and 808s in 18/32: drive (SansAmp, Decapitator),
harmonic enhancers (22), sub generators (5). Fixes 53/104: amp sim (21), drive (15), enhancer (8).
- Start: a clean, cold DI → amp sim or drive on the insert, moderate gain. Lost on small speakers →
  band-limited parallel drive: return 200 Hz–2 kHz (up to 5 kHz), driven hard, blended low.
  Enhancer: harmonics low, its frequency around 55–100 Hz (one pro: 65 Hz).
- Aim: ask the user to follow the bass line quietly or on a phone, then check the low end stays the
  same size on full-range speakers.
- Trap: enhancers and drive raise level and peaks — match them. Keep the distorted path out of the
  lows and centred. An over-distorted bass loses its notes: blend a cleaner copy. Phase between DI and
  amp sim: `reamix phase`.

**Kick.** Pros 20/64: drive for punch and break-up, enhancers or sub generators to be felt (10).
Fixes 15/103: sub generator (7), mostly mild drive (6), exciter for the beater click (2).
- Start: sub at 35–55 Hz, just enough that the trick is not heard; harmonics around 100–120 Hz;
  drive with the output lowered to match.
- Aim: ask whether the kick is felt more on big speakers, still heard on small ones, and still punches.
- Trap: sub generation on fast patterns or a busy low end clutters it; too much drive breaks the
  kick up and costs punch. An EQ boost at 60 Hz made one kick muddy where a generator did not.

**Snare, claps.** Pros 17/62: drive and lofi for dirt. Fixes 20/94: exciter (10), overdrive for snap
(4), parallel distortion for body, sustain or wire sound (4).
- Start: exciter from 1.5–3.5 kHz at a small mix; or drive or a clipper on a parallel path, EQ'd after.
- Aim: ask whether the crack is clearer without the snare getting louder or harsher.
- Trap: judge in the mix: one parallel distortion sounded awful solo and fixed the snare in context.

**Drum bus, rooms, loops.** Pros 45/90: drive or crush (18), tape (16), tube (7), lofi (6).
Fixes 29/123: tape, often driven hard (7), adaptive enhancer (9, one author).
- Start: bus — tape or tube lightly (one pro: 17 % mix); crush — drive hard with Mix ~30 % or on a
  parallel path; rooms and hats darker and dirtier with lofi.
- Aim: ask whether the kit sounds thicker and more of one piece while kick and snare still lead.
- Trap: drive brings up hats and cymbals; tape driven hard rounds spiky samples but can take the snap.

**Electric guitar.** Fixes 42/96, amp sims 24: on DIs, re-amps, a different model on each double.
Pros 12/57: drive on cleanly recorded parts. Start: restrained gain, HPF ~100–150 Hz, LPF 4–5 kHz.
Aim: notes and chords stay defined and the part sits without more level. Trap: an over-driven
recording needs less gain (re-amp the DI, a cleaner layer), never more.

**Acoustic guitar.** Fixes 10/52: exciter for sparkle (5), transformer or tape for a thin or sterile
one (4), low-gain parallel amp sim for mid definition (2; one needed phase rotation). Evidence thin.

**Keys, organ, synths.** Pros: growl on Rhodes and organ (drive, tube), lofi degradation. Fixes:
amp sims on a polite organ, Rhodes or clav (8/11); band-limited distortion to give a thin synth body
or set synths apart. Trap: full-range distorted synths swamp a mix — roll off their lows and highs.

**Mix bus.** Pros 34/85: tape (19/34), tube (7), console (5), Inflator-type density (3). Fixes 22/81,
tape 17. Ask before changing the master bus.
- Start: a tape emulation at its default calibration with drive that barely moves it (pros: a light
  touch; fixes 2–4 dB of drive); first in the chain, and before the limiter of a loud version (pros 11
  before, 3 after).
- Aim: with `reamix ab`, level-matched: does the mix hold together, the top a little softer, the lows
  a little rounder?
- Trap: easy to overcook (tape type and speed matter; one setting was rejected for lost clarity).
  If a mastering engineer follows, keep it light or leave it off (fixes 2).

**Master.** Pros 9, fixes 8: mostly tape (fixes: to smooth harsh highs); Inflator-type loudness only
on reference mixes, removed for mastering. Here mix bus and master are one track: the Mix bus rules
apply, and the result is a premaster (SKILL.md).

**Effect returns.** Distortion or lofi on delay and slapback returns sets the effect apart from the
dry voice (pros 5); de-ess before drive in a delay chain (1 fix).

## By problem

| complaint or finding | what fixes it | settings logic |
|---|---|---|
| lacks character: too clean, polite, cold next to a dirty band | drive or amp sim (fixes 38 of the 54 saturated), tape, lofi | match the arrangement's dirt; vary the amount by section |
| thin, lacks body | tube, tape, transformer, amp sim, parallel drive (32/81); EQ about as often (31–35/81) | low-mid harmonics; transformer where tube went woolly |
| dull, and EQ has nothing to lift | exciter (23/80); EQ when the top exists (56/80) | 1.5–5 kHz up, small mix, set with the full mix playing |
| bass gone on small speakers | band-limited parallel drive, amp sim, harmonic enhancer (18/30) | harmonics 200 Hz–2 kHz; the low end itself untouched |
| no weight, no sub to boost | sub generator or a sine layer; EQ when the fundamental exists (35/79) | 35–55 Hz, just enough; check on full-range speakers |
| buried | EQ (32/83) and rides (`reamix ride --vs-mix`) first; saturation (22/83) for density | more harmonics read as louder without the fader |
| harsh | mostly not saturation: EQ (62/85), multiband, dynamic EQ; tape or tube on an edgy vocal or harsh cymbals (10) | soft and darker; exciters make it worse |
| lacks punch, mud, too spiky | not saturation (9/74, 6/83, 1/41): compressor, transient tool, EQ | drive helps punch only as break-up on kick and snare |
| clipped or over-driven recording | low-pass or a cab model to hide fizz; a cleaner re-amp or layer; rarely more distortion to make it deliberate (1) | re-recording is the real fix |

## Chains

- **Insert or parallel.** Subtle colour goes on the insert. Heavy drive goes parallel (pros 34 mixes,
  fixes 34) so the dry keeps attack, level and lows. A plugin's own Mix, or REAPER's Wet on any
  plugin, blends without filtering; a send to a return (`rx.track_add`, `rx.send_add`) lets you filter
  and automate the distorted part alone.
- **Band-limit it.** High-pass before the drive so the lows do not drive it (150–600 Hz in the fixes),
  low-pass after it to cut fizz (1.2–5 kHz); 35 fixes filter around saturation. JS sstillwell/hpflpf on
  the return, or the plugin's own filters (Decapitator: LowCut before, HighCut after, then Mix).
- **Mono and phase.** Parallel drive and amp sims shift phase: listen in mono; if the blend hollows
  the low mids, flip the return's polarity (`rx.track_set(ret, {phase = true})`) and compare (4 fixes).
  Keep distorted bass paths centred.
- **Order.** No settled order with a compressor or EQ (pros 25/25, 34/33). Firm points: compress or
  limit before a drive or amp sim when its crunch varies with level (≈6 fixes); EQ after distortion to
  remove what it adds; saturation before any final limiter (pros 19, after 3). Several light stages
  stacked on one track are common (pros 24).
- **Automate the amount** by section — blend or drive with `rx.env_write(track, {fx = …, param = …},
  points)`: rising into choruses, or a distorted texture for one moment (pros, fixes 3).
- **Input level matters** (SKILL.md, gain staging): set the drive by the input, give level back at
  the output, then `reamix gain` again.

## Mistakes to avoid

- Judging by loudness: drive, exciters and enhancers all add level. Match it before `reamix ab`.
- More drive on an over-driven source: notes, chords and rhythm turn to hash (≈8 fixes).
- Distortion raising sibilance, noise, spill and kick ring: de-ess, gate or filter before it.
- Exciters overdone: ears get used to them in minutes; tinny, brittle, sibilant (3 fixes). Set them
  with the full mix playing, then back off.
- Bass enhancers and sub generators overdone (5 fixes): flab, cluttered lows. Check on several systems
  and again late in the mix; without speakers that reproduce subs, keep the generator low.
- Distortion that removes dynamics: strums and notes lose their onsets (3 fixes).
- Mix-bus tape or tube pushed until the mix loses clarity or dynamics (4 fixes, 2 pros).
- Treating harsh, muddy or punchless sounds with saturation first: those are EQ, dynamics or
  transient jobs; saturation fixes missing harmonics, not excess ones.
