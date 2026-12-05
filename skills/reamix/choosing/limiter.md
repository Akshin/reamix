# Choosing a limiter or clipper

Read before adding a limiter or clipper to a track, a bus or the master. The order of choice stays as in
SKILL.md: what is on the track → the user's preferences → this guide → `reamix plugins find`. This guide
gives the kind, the ranges and the aim; the plugin's card gives the exact controls and its own starting
values. Compression (levelling, punch, glue) is in `choosing/compressor.md`.

Evidence marks count articles: "pros 25/27" — 25 of the 27 professional mixes with a limiter at this
position; "fixes 24/29" — the same in amateur mixes reworked by an engineer; a bare number is articles.
Pros give few numbers; settings come mostly from the fixes, and two authors wrote most of those.
Gain reduction (GR) is on the loudest peaks, as the plugin's meter shows it.

**The reamix rule stands:** the premaster has no limiter on the master and peaks around −6 dBFS
(SKILL.md, step 8 of the mix). A loud version is made only when the user asks, and kept apart from the premaster.
Pros agree more than it seems: over half of their mix-bus limiters are on reference copies or removed
before mastering (pros 28/51), and loudness is the mastering engineer's job for many of them.

## Archetypes

| kind | how it behaves | picked for | how to find it | none installed: use instead |
|---|---|---|---|---|
| brickwall (lookahead) | exact ceiling; near-invisible at 1–3 dB; pushed hard it dulls drum attacks, pumps and flattens sections | master and mix bus (pros 47/51), vocal peaks (pros 11/13), track peaks (fixes) | `reamix plugins find limiter brickwall`, `find lookahead`; models: `find pro-l`, `find maximizer`, `find ultramaximizer` | ReaLimit: Ceiling −1.0, Threshold down until the loudest peaks lose 1–3 dB, Release slow end for less pumping; or JS loser/masterLimiter |
| character (tube, vari-mu, FET as a limiter) | rounds and thickens, adds some low end and saturation; not an exact ceiling | parallel drums, 808 and bass, vocal sums, piano; a room pushed hard for size (pros 9, fixes 7; each a different model) | `find limiter vari-mu` (few have a card), else `find vari-mu`, `find tube`; models: `find fairchild`, `find 1176` (Ratio 12/20/all), `find tg12413` | ReaComp: Ratio 10–20, Attack 1–5 ms, Knee 6–10 dB, Auto Release on, then JS loser/Saturation for colour; or JS sstillwell/1175 at Ratio 20 or All (clean) |
| clipper (soft or hard) | instant: shaves the peak itself with no attack or release; more level per dB of peak cut than a limiter, keeps transients' feel; adds crunch when pushed | drums: snare, hats, kick, drum bus (pros 5/8, fixes 12/16); before the final limiter | `find clipper`, `find soft-clip`, `find clipper gritty`; models: `find event horizon` | JS schwa/soft_clipper: Boost (dB) 2–4, Output Brickwall (dB) −1.0; JS loser/Saturation for a softer curve |
| multiband limiter / maximizer | limits each band apart, so a kick does not pull the whole mix down | a master that a full-band limiter dulls or pumps (thin: pros 2, fixes 1) | `find limiter clipper` (maximizers), `find comp.multiband` | ReaXcomp: fast attack, high 1-Ratio … 4-Ratio, 1–2 dB per band, before the final limiter |

Several limiters on one job sounded quite different (fixes 2): if the first one dulls or pumps, try
another kind before pushing harder. A limiter or clipper raises the level by what it takes off the
peaks, so every comparison must be level-matched: the card names the control (Unity Gain, Gain Match,
Link), or check with `reamix gain <track>`.

## By situation

**Master and mix bus — the premaster.** No limiter (reamix rule). Peaks above about −6 dBFS (`TP` of
the mix in `reamix analyze`): lower track or bus faders; the master fader stays at zero.
- Pros often judge the mix through a limiter at release loudness (pros 6–7) and remove it after. Here
  that is the loud version below: only when the user asks for it, and switched off
  (`rx.fx_enable('master', fx, false)`) whenever headroom is checked or the premaster rendered.
- Trap: a balance that works only through a limiter; the mix must stand without it.

**Master — a loud version (only when asked).** Brickwall last (pros 25/27, fixes 24/29); a clipper or a
second light limiter before it for more level (pros ~12 stacked two or more stages).
- Start: true-peak mode on, ceiling −1 dBTP (fixes 3 used −1 to −3 dB, lower before lossy encoding);
  Gain or Threshold until the loudest peaks lose 1–3 dB (fixes median ~2 dB); more only in stages.
- Aim: ask the user's target. Figures in the data: −13 to −14 LUFS for a finished DIY master (fixes 2),
  −11/−12 to judge a mix at release level, ~−9 for hip-hop approval copies (pros 1 each).
  Ask: is it louder without the drums going soft, the chorus still bigger than the verse, no crunch?
  Check section contrast with `reamix analyze --region` before and after.
- Trap: 8 dB of limiting lifted the verses above the choruses (fixes 1; cut to 2.5 dB with a clipper
  before). Three limiters dulled the drums where clipping did not (fixes 1). Loudness comes from the
  mix first: a lean, controlled low end and kick and bass sub not peaking together (≥3 articles).

**Lead vocal.** A fast limiter last, after the compressors (pros 13, 11 of them brickwall; fixes 12):
catch the syllables the compressors miss. Pros in hip-hop and pop push harder to keep the vocal in
your face (pros 5).
- Start: the card's peak-catching start; 1–3 dB on the loudest syllables only.
- Aim: no syllable jumps out; ask: do the loud words stay level with the rest without sounding clamped?
- Heavy limiting (~8 dB, fixes 1) only for a vocal that must cut through a dense band; a weak line
  ridden into it (automate the trim's `Adjustment (dB)` with `rx.env_write`) sounded better than a
  fader ride after it. A high-passed (1–1.5 kHz),
  crushed parallel copy blended low adds brightness and diction without esses (fixes 2).
- Trap: a limiter instead of levelling — it squashes; level first with a compressor and rides.

**Backing vocals and vocal bus.** Limit the group, not each voice (pros 11, mostly on the bus). Peaks 1–3 dB;
hard limiting keeps every word above a pumping track (pros 1). A clipper for level and peaks (pros 2).
Ask: do the words sit at one level under the lead?

**Kick and snare — uneven hits.** A limiter with a long release (fixes 7 for this; limiters on kick and
snare are mostly a fix habit: fixes 13 and 19, pros 5).
- Start: release 130–450 ms (long enough to pass the whole hit, short enough to reset before the
  next), soft knee, 2–8 dB on the loudest hits.
- Aim: every hit at one level, each still shaped as played. Ask: is the beat steadier without the
  attack getting smaller? A slow attack (~17 ms) passes the transient and hardens it (fixes 1).
- Trap: this removes performance dynamics; on a song that breathes, ride or edit hits instead.

**Snare, hats, percussion — too spiky.** Clipper (fixes 6, one author) or a fast, hard-knee limiter
(fixes 8); a transient designer is as common for this (fixes 21/41 of all spiky sources).
- Start: clip only the first spike of each hit, a few dB; soft curve for smooth, hard for crunch.
- Aim: the spike stops poking out, the hit keeps its body. Ask: does it stop stinging at high volume?
- Trap: a limiter alone pumped and distorted a spiky drum before it was tamed (fixes 1) — use a
  transient designer then.

**Drum bus and parallel drums.** Light limiting after the bus compressor (pros 6/10 brickwall), a
clipper for grit and weight (pros 4/10), a character limiter on a parallel path (pros 2).
- Start: limiter 1–2 dB; clipper 2–3 dB. Aim: denser and louder at the same peak level. Ask: does the
  kit hit harder without the cymbals turning to crunch? Trap: crunch on cymbals — less drive, or clip
  only kick and snare.

**Bass.** Limiter after the compressor for stray notes (fixes 4), or instead of it for lumpy notes
(fixes 6); a sub layer pinned hard so its level never moves (fixes 1); a character limiter on an 808
or a bass bus for saturation and small-speaker translation (pros 2); ~5 dB of soft clipping for
evenness and midrange density (fixes 1).
- Start: 2–5 dB, release ≥100 ms or the limiter's hold so the low notes do not distort.
- Ask: is every note there at one level, with no buzz on the low ones?
- Trap: fast release on low notes distorts — slower release, or a compressor (`choosing/compressor.md`).

**Guitars, keys, acoustic instruments.** Peak control only, 1–3 dB (pros 9, fixes 4; thin). Rounding
pick spikes: fast limiting (fixes 2); evening a DI before an amp simulator (fixes 1). Ask: are the
spikes gone and the playing still alive?

## By problem

| complaint or finding | what fixes it | settings logic |
|---|---|---|
| stray peaks (a hit, a note, a syllable) | limiter last on that track (fixes 39/53); a compressor less often (14/53) | fast, light, 1–3 dB; spread over sources rather than one hard stage at the end |
| too spiky, stinging attacks | transient designer (21/41), limiter (12/41) or clipper (6/41) | clipper or fast attack, hard knee, only the first spike |
| hits uneven in level | compressor first (`choosing/compressor.md`); a limiter with a long release levels hit to hit (fixes 16) | release 130–450 ms so the envelope survives |
| not loud enough next to the reference | not a mix problem: the reference is mastered. Loud version only when asked: limiter last (fixes 13/19), clipper before it | stages of 1–3 dB each, true-peak ceiling; balance, not loudness, is compared (SKILL.md) |
| `reamix analyze`: true peak over 0 at the output | lower bus or track faders to restore the −6 dBFS headroom; no master limiter | — |
| drums lost their snap after limiting | less GR; a clipper before the limiter, or clip instead (fixes 4); light limiters on drums and bass so the final one does less (fixes 2, pros 3) | the final limiter should barely move |
| verses as loud as choruses after limiting | the limiter is too deep: back it off; contrast comes from automation (SKILL.md, step 7 of the mix) | check `reamix analyze --region` per section |
| crunch or buzz on the master or the bass | too much clipping or too-fast release; true-peak mode and oversampling on | back off until it stops, compare level-matched |

Limiting does not fix lack of punch (compressor or transient designer), weight (EQ, saturation),
energy (arrangement, automation) or a buried part (EQ, automation).

## Chains

- **Last in the chain** in about three of four chains where the order is known, pros and fixes alike.
  On a track, after the compressor (pros 18, fixes 14): the compressor shapes, the limiter catches what
  it lets through. Only dither (if any) comes after the last limiter on the master.
- **Clipper before limiter** on the master or drum bus (pros 4, fixes 4): the clipper takes the shortest
  peaks, the limiter holds the level with less work.
- **Light stages instead of one hard stage.** Two limiters of ~2 dB each sounded louder and punchier than
  one doing 4 dB (fixes 1); pros stack two to four on loud masters (pros ~12). Spreading 1–3 dB over
  drums, bass and vocals keeps one 7–8 dB master stage — which changes the balance and ducks one part
  with another — from being needed (fixes 2, pros 3).
- **Parallel limiting** (pros 7): crushed, blended under the dry on vocals or drums; as in parallel
  compression, filter the return (`choosing/compressor.md`).
- **Latency.** Lookahead limiters delay the track; REAPER compensates in playback, but it is heard while
  recording, and a plugin that does not report it (the card says so) causes comb filtering on tracks that
  sum with related ones. Read the card's traps before putting one on a single drum mic.

## Mistakes to avoid

- A limiter left on the premaster's master, or a balance that only works through one.
- Judging a limiter by ear without matching level: louder always wins.
- Deep final limiting (≥6 dB): verses rise, drums go soft, the ear tires; one fix was judged
  over-limited in hindsight. Most heavy settings in pro mixes are on reference copies, not deliveries.
- A sample-peak ceiling at 0 dBFS: inter-sample peaks clip after conversion. True-peak mode on, or
  ceiling −1 dB.
- Fast release on bass and kick lows: distortion.
- Track limiting as a default: student mixes use it on ≤5 % of tracks; here it is a fix for a named
  problem (peaks, spikes, uneven hits), not a habit.
- Pros' track limiters on everything come mostly from one engineer's template; the fixes' clippers on
  snare and hats from one author. Treat them as options, not rules.
