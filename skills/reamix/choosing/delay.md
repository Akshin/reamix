# Choosing a delay

Read before adding or choosing a delay or echo. The order of choice stays as in SKILL.md: what is on the
track → the user's preferences → this guide → `reamix plugins find`. This guide gives the kind of delay,
the times, the routing and the aim; the plugin's card gives the exact controls and its own starting values.

Evidence marks count articles: "pros 20/80" — 20 of the 80 professional mixes that use a delay;
"fixes 15/90" — the same among the 90 amateur mixes where an engineer added one. Pros name note values and
devices, rarely numbers; ms, feedback and filter figures come from the fixes (one author wrote over half
of them). "Tested" marks a rule confirmed in blind listening tests. The user's ear decides.

## Archetypes

| archetype | how it behaves | picked for | how to find it | none installed: use instead |
|---|---|---|---|---|
| tape echo | repeats darken, saturate and wobble a little; sits behind the dry; the classic slapback | slapback on vocals (12 of 25 pro slaps), guitar solos, vintage colour | `reamix plugins find tape-delay`; models: `find space echo`, `find echoplex`, `find re-201` | ReaDelay single tap: `1: Length (musical)` 0.00, `1: Length (time)` 80–140, `1: Feedback` -inf, `1: Lowpass` 3000–5000, `1: Hipass` 300; grit from JS loser/Saturation after it on the return. No wobble |
| digital | exact, clean, recallable repeats; synced, ping-pong, multi-tap | the synced vocal aux (pros 39/63 lead vocal), ping-pong, pre-delay into a reverb | `find digital-delay`; `find delay clean` | ReaDelay itself |
| multi-mode (EchoBoy-type) | one plugin from clean digital to tape, analog and lo-fi, with ping-pong and rhythm modes | everything; the most used delay by pros (36/80 mixes) | `find echoboy`, `find timeless`; `find tape-delay digital-delay` | ReaDelay set as the row of the kind you need |
| analog (BBD) | dark, soft, slightly lo-fi repeats; heard as texture more than echo | lo-fi vocal echo, guitar width; thin evidence (5 mixes) | `find bbd delay`; `find memory man` | ReaDelay with `1: Lowpass` 2000–3000 and a touch of JS loser/Saturation |
| multitap | several taps in a pattern, little or no tail | widening backing vocals, bounce on percussion, a fake echo tail without feedback; thin (9 mixes) | `find multitap` | ReaDelay: extra taps are added in its window only (card trap); or two returns with one tap each (1/4 and 1/2) |
| character / pitch | degraded, pitch-shifting or shimmering repeats | ear candy, solos, middle eights, spot effects (fixes 8) | `find delay lofi`, `find delay gritty`; `find crystallizer`, `find primaltap` | ReaDelay `1: Resolution` 8–12 bits plus `1: Lowpass`; JS loser/Saturation after it |

Short taps under ~50 ms (Haas, doubling) fuse with the dry: they are width tools, in `choosing/width.md`.
Some delays duck their own repeats under the input (built-in ducking: the card says so; a fresh instance
may already duck, read its traps). A plugin without a card is found only by its name. Pros used two to
five delays per vocal (≥2 in 36/63): a slap and one or two synced echoes is the usual set.

## Time: sync it

- **Echoes are set to note values (tested):** beat-locked delays clearly beat off-grid ones, and an
  off-grid echo scored worse than no delay at all. For a vocal the eighth note won on nearly every
  song; the quarter only on a slow ballad. Pros most often name the quarter (20/80 mixes), then the
  eighth (17/80); the fixes add 3/16 (9 mixes, one author) for a rolling, less predictable feel.
  Use the plugin's sync mode; in ms a quarter is 60000 / BPM (the project tempo).
- **Slapback is set in ms and not synced:** 80–140 ms (pros' stated times 90–150, fixes 55–115), no
  feedback. Shorter than ~50 ms it fuses into a double instead of an echo.
- **Doubling / Haas:** 10–30 ms, one tap, no feedback — `choosing/width.md`.
- Exceptions, all single cases: echoes nudged slightly late or swung so they sit back in the groove; an
  unsynced, band-limited ~500 ms delay stayed audible in a busy mix where synced ones vanished; a
  70–120 ms slap on a fast solo sounded off-time, an eighth note worked.

## By situation

**Lead vocal.** On a send (pros 57/63, fixes 49/50), one to three returns: a slap and a synced echo.
Multi-mode or digital for the synced echo (pros EchoBoy 26, digital 39/63), tape for the slap.
- Start slap: 80–140 ms, feedback none, HPF ~300–450 Hz, LPF ~5 kHz, low on the send.
- Start echo: 1/8 (tested) or 1/4, 2–3 audible repeats (ReaDelay `1: Feedback` about -12), HPF
  300–400 Hz, LPF 4–6 kHz, 100 % wet on the return.
- Aim: space and sustain without distance — felt more than heard under the singing, audible at phrase
  ends. Ask: does the voice stay close and the words clear, while the gaps feel alive?
- Trap: echoes blurring lyrics (≈8 fixes) or repeating esses (≈10) — duck the return from the vocal and
  de-ess the feed (Chains). A vocal delay on a sparse verse is exposed: automate it by section.

**Throws and section changes.** Pros ride delay sends per word or section (20/80), fixes too (19/90):
a phrase end or one word thrown into a long feedback echo, the delay muted in verses and up in choruses
or the reverse, dipped during fast lines. Pros also copy the phrase to its own track with the delay as
an insert (≈5). Here: a `JS:utility/volume` first on the throw return, its `Adjustment (dB)` automated
with `rx.env_write` (`{fx = …, param = …}`), opens the input while the tails ring on.

**Backing vocals.** Digital or multi-mode, on a send or an insert (pros 10 each of 19). More delay than on the
lead pulls them behind it (1 fix); ping-pong or multitap widens a stack; sharing the lead's delay keeps
them in its space. Start: 1/8 or dotted 1/8, very light. Ask: do they sit behind and around the lead?
Trap: a compressor after an insert delay raises the repeats — keep the delay lower.

**Electric guitar.** The width and size tool in the fixes (29 mixes): an echo of a panned guitar on the
opposite side (≈14 fixes), ping-pong, or a Haas tap for a mono part; tape or 1/8 feedback echo with high
cut for a solo (400–600 ms, cut above ~3 kHz). Pros: EchoBoy, short slaps L/R (90/125 ms), rhythmic
1/16–1/4 delays split across the sides.
- Start: 1/8 or 1/4, no or low feedback for a rhythm part; more feedback and darker for a solo.
- Ask: is it wider and longer while the part stays tight with the drums? Trap: on chugging riffs a synced
  delay hid behind the notes or blurred the rhythm (1 fix); a delayed copy as a fake double gets phasey —
  a real double or a different amp sound works better.

**Keys and synths.** Synced echo or ping-pong panned opposite the dry for width and identity (fixes 15);
delay preferred over reverb on piano by one pro. Start: 1/4 or 3/16, opposite side, little feedback.
A quarter-note echo panned opposite made every second note clear of the kick (1 fix). Ask: does the
part get its own place without washing the harmony?

**Drums and percussion.** Little and seldom (pros 9/80); transient sources tolerate less delay (partly
tested). Uses: a snare slap 90–100 ms in dry sections; a single synced tap below audibility, HPF 100 Hz,
to thicken a kit; 1/8 repeat on hats or cymbals into a room for sustain; claps with two taps 70/90 ms;
dub spins on fills (automated). Trap: snare echoes heard as echoes — soften the repeat's attack with a
transient tool on the return (2 fixes). Delay wideners make percussion flam: widen it another way.

**Bass.** Almost never (3 mixes in all; tested: low frequencies tolerate less delay). If it is a feature,
HPF the return hard and keep the low end dry.

## By problem

| complaint or finding | what fixes it | settings logic |
|---|---|---|
| too dry, but reverb clutters or pushes it back | synced delay instead of (more) reverb (fixes ≈21, mostly one author; tested: a good delay can replace reverb) | 1/8 or 1/4, little feedback, filtered; it fills gaps in time instead of masking the dry |
| needs size, a bigger space | delay into the reverb, or a longer echo with more feedback in the big sections | the reverb grows with the rhythm, less wash than a longer decay |
| lacks sustain | single tap or low feedback 1/8–1/4, low-cut, often into a reverb; compression is the other answer | felt rather than heard |
| narrow or one-sided | echo panned opposite, ping-pong, Haas tap; width plug-ins and pitch-shift wideners are the alternatives | a note value for audible echoes, 10–30 ms for fusion; check mono |
| lacks character, static | tape, lo-fi, distorted or pitch delays; different delay per section; spot effects automated in | distinct from the dry so the dry stays forward |
| lyrics blurred, too wet | duck the return from the dry vocal (4–6 dB), dip the send on fast lines, fewer repeats | judge feedback with drums and bass muted |
| esses or consonants echo | de-ess the send or return, harder than on the vocal | a fixed-level feed: a de-esser after a ridden send misses esses |
| muddy, low-end build-up | HPF the return 250–450 Hz (100 Hz on drums) | low frequencies tolerate little delay (tested) |
| echo inaudible in a busy mix | band-limit it (1–7 kHz), saturate it, or unsync it slightly | audible by colour, not level |
| echo pushes the vocal back | darker, drier, shorter slap or ducked echo; less level | a reverb delayed ~150 ms by a tape echo kept one vocal up front |

Not a delay job: sustained parts lost among pads (re-arrange; delay and reverb do not unmask them), a
continuous noise wash, a riff that needs to be tight (loop or edit it).

## Chains

- **Send/return.** A delay return track in the `SENDS` folder (the empty `Delay` there, or
  `rx.track_add(name, {after = "SENDS"})`; `rx.send_add`), 100 % wet: ReaDelay `Dry` -inf,
  multi-mode `Mix` 100 (card traps). Share one return among parts that should blend; give a featured
  part its own. Insert only when the delay is part of the instrument's sound.
- **On the return, in this order:** de-esser (JS Liteon/deesser; `choosing/dynamic-eq.md`) → delay →
  filters (the plugin's own or ReaEQ) → saturation or modulation if wanted → ducking compressor.
  Ducking: ReaComp on the return and `rx.sidechain(vocal, return, comp)`; ReaComp's detector input
  switches on by itself.
- **Delay into reverb.** A send from the delay return to the reverb return (pros ≈11, fixes ≈15)
  lengthens the reverb and smooths the repeats; a delay before a reverb also acts as its pre-delay.
- **Stereo.** Keep repeats where the source sits or on the opposite side; a delay that sums to mono puts
  off-centre echoes in the middle and narrows the mix. Check width edits in mono (`corr` in
  `reamix analyze`).
- **Level.** Set the amount with the send, not the plugin; start silent and raise until it is felt.

## Mistakes to avoid

- An unsynced echo where a synced one was meant: worse than none (tested).
- Feedback left high: repeats pile up and blur the mix (judge with drums and bass muted).
- Unfiltered returns: low-end mud and repeats as bright as the dry, competing with it.
- Esses and consonants bouncing in the echoes; long echoes over fast lyrics.
- One static delay level for the whole song: verses exposed, choruses swamped — ride it by section.
- A 16th-note vocal delay sounded like a small room (fixes: replaced by a quarter); a long slap on a fast
  part sounded late.
- Delay modulation detunes pitched parts (bells, piano); Haas and short delays comb-filter in mono.
- Parts recorded with their delay printed already sound distant (3 fixes): add little or none.
- Not ruled by the data: the exact feedback amount, mono vs stereo returns and which note value per genre
  — by ear.
