# Choosing width and modulation

Read before adding a widener, imager, doubler, chorus, flanger, phaser, tremolo or rotary effect, and
before narrowing or mono-ising anything. The order of choice stays as in SKILL.md: what is on the track →
the user's preferences → this guide → `reamix plugins find`. This guide gives the kind, the ranges and
the aim; the plugin's card gives the exact controls and its own starting values.

Evidence marks count articles: "pros 23/36" — 23 of the 36 professional mixes that put a width or
modulation effect on this source; "fixes 20/35" — the same in amateur mixes reworked by an engineer.
Numbers are rare (under ten articles give cents or ms) and two engineers wrote most of the fixes, so
these are habits. Panning comes first (step 4 of the mix); this is step 6, and every width edit ends with a mono
check: `reamix analyze` → `corr` and `width` of the track and the mix.

## Archetypes

| kind | how it behaves | picked for | how to find it | none installed: use instead |
|---|---|---|---|---|
| pitch doubler (micro-shift) | two short delays (10–25 ms), each detuned a few cents the opposite way, panned L/R; sounds like a second take, widens without moving the dry part | lead vocal width (pros 23/36, fixes 20/35), backing vocals, synths, shared "doubler aux" | `find double`, `find microshift`, `find doubler`, `find h3000` | ReaPitch on a return: its `width` start, a second shifter at the opposite cents added in its window; or two returns, each ReaPitch (`Dry` -inf, `1: Shift (cents)` ±5–10) panned hard L and R |
| ADT (tape double) | a copy that drifts randomly in time and pitch around the original; more natural than fixed detune | thicker lead vocal or guitar (fixes 7, pros 1) | `find adt`, `find double tape` | ReaPitch copy at a few cents plus a 20–40 ms ReaDelay tap; static, so less natural |
| Haas | dry on one side, one 8–30 ms copy on the other; big width from one mono part | single guitar or mono part (fixes ≈9, most of them delays), mono crash or hat | `find readelay`, `find time adjustment` | ReaDelay on a return: `Dry` -inf, `1: Length (musical)` 0.00, `1: Length (time)` 10–25, `1: Feedback` -inf; pan dry and return apart |
| mid-side / imager | turns the side signal up or down; clean, nothing happens on a mono source | widening synths, BVs, buses (pros 28); narrowing overheads and wide stereo parts (fixes 14 of 24 width-tool fixes narrowed) | `find mid-side`, `find imager`, `find width` | JS sstillwell/stereowidth: `Width Boost (dB)` to widen, `Center Boost (dB)` to narrow, `Gain (dB)` about -6; to narrow only: `rx.track_set(track, {width = 0.5})` (1.0 = as is; works only in REAPER's stereo-pan mode, confirm with `reamix analyze`) |
| multiband imager / mono lows | width per band; mono below a crossover | mix and music buses, wide keys and strings (pros 9); lows mono at 60–150 Hz (pros 4, fixes 2) | `find imager`, `find width multiband` | no stock equivalent: keep the low sources mono and the wideners' returns high-passed |
| decorrelation / spectral | splits bands alternately L/R or pans by frequency; collapses cleanly to mono | mono-safe width on percussion, drums, a dual-mono recording (fixes 6) | by name only, no card type: `find wider` | none; use the mid-side tool lightly |
| chorus / ensemble | modulated short delay; Dimension-style ensembles widen and soften with little wobble | pads, strings, clean guitar, BVs (pros 21, fixes 31); bass width with the lows filtered | `find chorus`, `find dimension`, `find ce-1` | JS:sstillwell/chorus_stereo (no card): `Rate (Hz) (0=tempo sync)` under 1, `Channel Rate Offset (Hz)` for width, `Wet Mix (dB)`, `Dry Mix (dB)` |
| flanger | very short swept delay with feedback: jet sweep, tape flange | spot effects, flanged delay/reverb returns, static pads and synths (pros 15, fixes 12) | `find flanger`; tape flanging: `find adt` | JS:guitar/flanger (no card): `Length (ms)` 1–6, `Rate (Hz)` slow, `Feedback (dB)` |
| phaser | sweeping notches without pitch wobble; smooth at low feedback | movement on keys/Rhodes and pads, telling two similar parts apart (pros 8, fixes 11) | `find phaser` | JS:guitar/phaser (no card): `Rate (Hz)`, `Range Min (Hz)`, `Range Max (Hz)`, `Feedback (dB)` |
| tremolo / autopan | level or pan LFO, best tempo-synced | rhythmic chop on guitars and synths, moving BVs or delays (pros 11, fixes 8) | `find tremolo`, `find pan modulation`, `find panman` | JS:guitar/tremolo (no card): `Frequency (Hz)`, `Amount (dB)` (0 = full chop, -60 = none), `Stereo Seperation` 1 = autopan; whole Hz only, not synced |
| rotary | Leslie: horn and drum at two speeds, crossover; adds grit and movement | organ, clean guitar, synths; subtler mover than autopan (fixes 10, pros 1) | `find rotary`, `find leslie` | none close: slow stereo chorus plus a light autopan |

Vibrato (pitch LFO only) is too thin in the data (1 fix): a chorus with one voice and the dry turned
off is one. A plugin without a card is found only by its name, so also search by model (`find center`,
`find dimension`). A different widener per part beats one widener on everything: each has its own
side-effect, and they stack (3 fixes say so explicitly).

## By situation

**Lead vocal.** First choice a pitch doubler on a send (pros 23/36, 19 of them a send; fixes 20/35);
ADT or chorus on a send as the softer alternatives; flanger and phaser go on the vocal's delay and
reverb returns (pros ≈10), not on the dry vocal, except as a section effect.
- Start: ±5–10 cents, 10–15 ms with the two sides 2–5 ms apart, return 100 % wet; send low (one fix
  sat it 15 dB under) and raise until felt; return high-passed at 450 Hz–1 kHz (fixes 6) so only
  the top spreads.
- Aim: a bigger, closer vocal that stays dry and centred. Ask: does it feel wider and more present
  without sounding chorused or doubled, and does the vocal stay in the middle?
- Trap: too much sounds chorused (fixes 2); then lower it, or use a short side-only echo (a mono 10 ms
  delay with one side polarity-inverted, high-passed): width that vanishes in mono. Keep the dry lead
  centred: widen it through the return, not by spreading the track (pros: send 19, insert 4).
  Automate the send by section as the plan says (pros 1 more in choruses; fixes 1 more in sparse
  verses).

**Backing vocals.** Pitch doubler (pros 13/26), mid-side widening or a centre-reducing tool (pros 4,
fixes 1), autopan (pros 5), Dimension-style chorus for an ensemble (fixes 1).
- Aim: the BVs leave the centre to the lead and spread wide. Ask: is the lead clearer while the
  stack sounds wider and more like a group?
- Trap: tightly edited doubles can sound slick; a slow vibrato at different rates per double
  (≈1.4 and 2 Hz) loosens them (fixes 1). Give BVs more effect than the lead, not the same.

**Electric guitar.** Width comes first from panning doubles hard (a tested rule: hard panning is fine).
A single part: Haas (fixes 9, 8–30 ms) or a pitch doubler; a mono-safe decorrelator if it must hold
in mono. Character: tremolo (fixes 7), rotary (3), chorus/Dimension for a 12-string swirl, phaser
to separate two similar guitars (2).
- Start Haas: 12–25 ms, no feedback, dry ~30 % one side, copy ~50 % the other, time tuned while the
  user listens in mono (fixes 4). Tremolo: 16ths or 8ths synced, depth backed off from full.
- Ask: is the guitar wide while the image stays balanced left to right? (Tested: hit records keep
  L/R energy within ≈1 dB.)
- Trap: Haas and copy-delayed doubles comb in mono; a different amp sound on the second copy works
  better than the same sound delayed (fixes 1). Acoustic guitar is thin in the data (pros 3, fixes 4):
  chorus or a doubler send at −15 dB.

**Bass.** Usually not widened; when it is, chorus or a doubler on a send with the return high-passed
around 100–200 Hz, or band-limited (fixes 10/14, mostly one engineer; pros 4/11 doubler, 3 flanger).
- Aim: a mono bass in a sparse mix sounds less point-like and blends. Ask: does it spread a little
  while the low end stays as solid and centred as before?
- Trap: modulation in the lows makes them unstable, and the chorus delay time changes the bass
  tone (fixes 2). Mono below ~90 Hz cured a drifting L/R phase on a stereo bass (fixes 1).

**Keys, synths, pads, strings.** Imager or mid-side widening (pros 5), chorus/ensemble (pros 5,
fixes 9), a pitch doubler (pros 5). Movement on static parts: flanger, phaser, rotary (fixes 14,
mostly one engineer); tremolo synced to 16ths turns a pad into rhythm (fixes 3).
- Aim: wide parts frame the vocal and clear the centre. Ask: does the vocal sit clearer, and does
  the part move without drawing attention?
- Trap: a very wide close-miked piano or synth distracts, worst in the lows: narrow it (fixes 3),
  lows mono below ~150 Hz (fixes 1). Widen in the chorus or pre-chorus if the plan asks for contrast.

**Drums and percussion.** Overheads and kits are narrowed more often than widened (fixes: too wide
11, overheads 6): pan the overheads in (≈50 %) or narrow with mid-side. Kick, snare and their
low end stay centred (tested rule). Widen claps, shakers, hats out of the centre to leave the snare alone
(pros 2); a mono crash or hat: Haas 9–21 ms (pros 1, fixes 1).
- Trap: delay-based wideners flam percussion (fixes 1): use mid-side or a decorrelator there.
  Flanger on a drum fill or intro is a spot effect, automated in and out.

**Effect returns.** Modulate delay and reverb returns rather than the dry part (pros ≈10: flanger,
phaser, Dimension, autopan on the return). A reverb return can be widened with mid-side (fixes 2).

**Mix bus and master.** Mid-side side lift (pros 8) or a multiband imager (pros 5): lows mono below
60–150 Hz, a little more width up top. Pros state at most +1 to +3 dB of side; fixes used a factor
of 1.04. Width rising into the chorus is the pro use (3). Ask before changing the master bus
(SKILL.md). Trap: master widening thinned stereo guitars (fixes 1), and global widening helped
only some parts — widen the parts instead (fixes 1).

## By problem

| complaint or finding | what fixes it | settings logic |
|---|---|---|
| narrow, point-source, mono-sounding mix | panning and arrangement first (fixes 22/78); then pitch doubler (26), chorus (16), short or opposite-panned reverb (15) and delays (14), mid-side (8) | widen the parts around the backbone, not the backbone; several methods on different parts |
| too wide, confused image | pan narrower or keep one channel (fixes 9/18), mid-side narrowing (6) | overheads ~50 %, a stereo instrument to a smaller spread; lows mono |
| part disappears or changes in mono | a spaced pair or multi-mic: `reamix phase`, polarity, delay (phase-align 34/49); a widener: less of it, high-pass its return, a decorrelator | the cancelling part is the side signal; keep lows and the backbone mono |
| thin vocal or guitar | doubler or ADT (fixes 8), chorus (3); a real double is better if it exists | the copy under the dry; random drift beats static detune (fixes 1) |
| static, plain, dated | chorus, flanger, phaser, rotary, tremolo (fixes 24) | slow rates (under 1 Hz), modest depth; one effect per part |
| lacks drive or rhythm | synced tremolo chop or autopan (fixes 4) | 16th or 8th notes, depth below full |
| centre crowded, lead masked | mid-side to lower guitars' or BVs' mid, pan doubles out (fixes 3); phaser or ring mod to set a part apart | lower the competitor's centre, not the lead's |
| lows loose or muddy after widening | high-pass the widener's return, mono the lows below 60–150 Hz | tested rule: content below ≈200 Hz stays central |
| sections all the same width | automate the send or width parameter by section (`rx.env_write`) | verses narrower and drier, choruses wider |

## Chains

- **Send or insert.** Doublers, Haas copies and bass chorus on a return track (`rx.track_add`,
  `rx.send_add`), plugin 100 % wet, its own dry off; one shared doubler aux can serve lead, BVs and
  keys at different send levels. Imagers, tremolo, rotary and flanger on parts sit on the insert.
- **On the return:** a high-pass (and, for vocals, a low-pass or less of the mid) before or after the
  widener; a mid-side tool after the doubler pushes it wider (pros 2).
- **Order.** Modulation goes after delay or reverb when it colours their returns; a widener and a
  reverb on one vocal are separate returns.
- **Automation.** Width is a section tool: send level or a width parameter with `rx.env_write`
  (`{fx = …, param = …}`), then `reamix analyze --region` for neighbouring sections — `width`
  should differ as the plan says.
- **Level.** Wideners and imagers change loudness (JS stereowidth adds 6 dB at defaults): match it
  (`reamix gain`) before `reamix ab`, or the wider version wins by level.

## Mistakes to avoid

- Widening the backbone: kick, snare, bass lows and the lead vocal stay centred and mono (tested rules).
- No mono check: after every width edit read `corr` and `width` in `reamix analyze` (corr near 0 is
  very wide, below −0.2 out of phase) and ask the user to listen in mono (a tested rule).
- Lows through a widener or chorus: high-pass the return; this is the most repeated fix.
- One widener on everything, or on the master instead of the parts: side-effects stack.
- Treating Haas as panning: level panning is the default (tested); Haas is a width effect.
- Too much doubler on the lead: it turns into chorus; keep it under the dry and subtle.
- Wide stereo instruments everywhere: the image gets confused; narrow some to make others feel wide.
- Untempo'd tremolo or chopping at a rate that fights the groove: sync it, then back the depth off.
- Offer character modulation as a choice: one band preferred the version without the flanger.
