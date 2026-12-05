# Choosing a compressor

Read before adding or choosing a compressor. The order of choice stays as in SKILL.md: what is on the
track → the user's preferences → this guide → `reamix plugins find`. This guide gives the kind of
compressor, the ranges and the aim; the plugin's card gives the exact controls and its own starting values.

Evidence marks count articles: "pros 44/91" — 44 of 91 professional mixes that compressed this source;
"fixes 22/79" — the same in amateur mixes reworked by an engineer. Settings come mostly from the fixes
(pros rarely give numbers). The data leans to pop, rock, indie, hip-hop and R&B; little EDM.
Gain reduction (GR) below is on the loud parts, as a meter shows it; most of these are habits, not laws:
the user's ear decides.

## Archetypes

| archetype | how it behaves | picked for | how to find it | none installed: use instead |
|---|---|---|---|---|
| VCA | clean, exact, attack and release do what they say; punch, snap, glue, pumping on demand | mix bus (pros 39/61), drum bus, kick, snare | `reamix plugins find vca`; models: `find ssl`, `find dbx`, `find 2500` | ReaComp: Knee 0–3 dB, RMS size 0–5 ms, Attack 10–30 ms, Release ~100 ms or Auto Release. Bus glue: JS sstillwell/expressbus |
| FET | very fast, forward, bites and adds grit; aggressive next to an opto | lead vocal (pros 44/91), bass (pros 16/63), guitars, crushed parallel ("all buttons") | `find fet`; `find 1176` | JS sstillwell/1175 (`find 1176` finds it: 1176 controls, clean, no grit), or ReaComp Attack ≤1 ms, Release 50–150 ms, Knee 0; grit from a saturator after it |
| opto | slow, program-dependent, smooth; follows a voice, adds size; does not catch fast peaks | lead vocal (pros 31/91, fixes 23/79), bass (pros 11/63) | `find opto`; `find la-2a`, `find la-3a` | ReaComp: Ratio 2–4, Attack 10–40 ms, Auto Release on, Knee 10+ dB, RMS size 10–20 ms |
| vari-mu | gentle, slow, warm and thickening, little audible squeeze; slow times suit long-sustain sources | vocals and vocal bus, mix bus (pros 10/61), drums, bass | `find vari-mu`; `find fairchild`, `find 670` | ReaComp: Ratio 1.5–2, Knee as soft as it goes, Attack 20–30 ms, Auto Release; warmth from gentle saturation after |
| diode | colour, body and midrange; few stated reasons | drum bus and parallel drums, mix bus | `find diode`; `find 33609`, `find 2254` | no close imitation: a VCA setting plus saturation; the data is too thin to model it |
| multi-mode (Distressor) | clean to crushed, with grit and distortion when pushed | hard parallel on vocals and drums (pros 8/49 parallel), lead vocal, bass | by name: `find distressor`; also `find shadow hills` (gentle mix-bus colour) | ReaComp Ratio 8–10, Attack ~1 ms, Release ~50 ms on a parallel path, saturator after; or JS 1175 at Ratio All |
| digital | transparent, exact, does not sound like compression; the usual ducking tool | level work on vocals, backing vocals (pros 12/29), bass (pros 21/63); side-chain ducking | `find comp digital` (`digital` alone also lists delays) | ReaComp itself |

Multiband (`find comp.multiband`) is not a default: pros use it mostly on vocals (27/91), the fixes on bass
lows (19/55) and on masters. Channel strips with a compressor (`find channel-strip`) are mostly VCA (SSL).
A plugin without a card is found only by its name, so search by model too. Nine fixes tried several
compressors on one job and found them quite different: if the first kind does not land, offer another.

## By situation

**Lead vocal.** First choice FET (pros 44/91, fixes 22/79) or opto (pros 31/91, fixes 23/79); digital
for clean level work (pros 39/91); vari-mu or Distressor for colour. Two in series is common (pros 36/91):
see Chains.
- Start: ratio 3–4, attack ~10 ms (FET faster), release 40–150 ms or auto.
- Aim: 4–8 dB in total on loud phrases (fixes median 7.5 dB; pop and metal go to 18–20 dB — no ceiling),
  spread over two stages. Ask: does the vocal stay in front on the quiet words without the loud lines
  jumping out; do the esses, breaths and mouth noise get louder?
- Trap: compression lifts sibilance and noise. Turn loud consonants down before it (an envelope on the
  trim's `Adjustment (dB)`, `rx.env_write`); de-ess after it (`choosing/dynamic-eq.md`); on a soft,
  intimate vocal compress barely and finish with automation (`reamix ride`). An edgy FET worsens a harsh
  vocal (1 fix) — try an opto there.

**Backing vocals.** Digital (pros 12/29), VCA or FET (8/29 each), opto. Pros compress the group
(16/29) about as often as each voice (18/29).
- Start: ratio 3–8, fast-to-medium attack. Aim: firmer than the lead is fine (fixes 6–12 dB, thin:
  4 mixes) — they must sit still under the lead. Ask: do the doubles stay under the lead and move as one?
- Trap: bus compression alone can leave single voices poking out; then compress those voices too.

**Kick and snare.** VCA (pros kick 16/30, snare 15/26: SSL channel, dbx 160); FET second; the fixes
often used stock digital ones (kick 10/24).
- Start: ratio 4–6, attack 10–20 ms so the front of the hit passes, release 50–100 ms, back before
  the next hit.
- Aim: 3–6 dB. Ask: does the hit come out sharper and more even, with the beater/stick still leading?
- Snare has two opposite moves (fixes): very fast attack, high ratio (8–10:1, up to 12 dB) to knock the
  stick spike down and raise the body; or a longer attack (~6 ms, longer than the kick's) for bite.
  For snare, pros prefer parallel (10/26): ghost notes, snap, no thin sound.
- Trap: a 1 ms attack shaved a snare's bite (fixed at 6 ms). Evenness without a compressed sound: a
  hit-level tool (Drum Leveler type, fixes 5) or a long-release limiter (`choosing/limiter.md`). Spill
  triggering it: side-chain filter on the upper mids.

**Drum bus, room, overheads.** VCA (pros 22/56, fixes 12/51: SSL G bus, API 2500), then colour boxes
(diode, vari-mu, FET, tape-style). Pros split it across parallel (29/56), bus (24/56) and insert (21/56).
- Start (bus): VCA ratio 2–4, attack ~10–30 ms, release ~100 ms or auto, side-chain high-pass.
- Aim: 2–6 dB on the bus (fixes median 6 dB); rooms may be smashed. Ask: does the kit sound bigger and
  more of one piece while kick and snare keep their front?
- Trap: bus compression dulls kick and snare or sucks the kick's lows (~19 fixes): longer attack,
  side-chain HPF 40–120 Hz, or send kick and snare around it. Heavy compression makes cymbals harsh or
  washy: keep overheads light or out of the crush. Wanted rock pumping: ~10 ms / ~100 ms, 4–8 dB.

**Parallel compression.** FET "all buttons" or Distressor (pros 17/49 FET, 8/49 Distressor), VCA
(14/49). Sources: drums first, then lead vocal, snare, acoustic guitar.
- Start: ratio 8–10 (FET: all buttons), fastest attack, release 25–70 ms.
- Aim: crushed, 10–20 dB on the parallel path, blended well under the dry (start silent, raise until
  it is felt). Ask: is it denser and bigger while the hits keep their attack?
- Trap: crushing lifts cymbals, hats and hiss — cut the top of the return. The lows go either way:
  crushing lifts them (HPF or low shelf down, 3 articles) or the return turns clicky (low lift, 4):
  decide by ear. Automate the blend by section if the chorus needs more.

**Bass.** Digital (pros 21/63, fixes 17/55), FET (pros 16/63), opto (pros 11/63, fixes 9/55);
vari-mu for a round, steady low end.
- Start: ratio 4, attack ~10 ms, release 70–150 ms.
- Aim: 3–6 dB (fixes median 5). Ask: do all notes come out equally, the low ones too, without a choked or
  distorted sound? DI needs more than amp or distorted channels (the amp compresses already).
- Trap: very fast attack/release distorts bass (seen with FETs). An uneven low end: treat the lows
  apart — multiband or a low-only compressed parallel (fixes ≥5). One-off loud notes: ride them instead. Kick masking: ducking
  (Chains).

**Electric guitar.** Little and light (pros). FET (pros 8/33), VCA channel strip (7/33) or opto (6/33).
- Start: ratio 3–4, attack 2–4 ms, release ~100 ms. Aim: 2–4 dB. Ask: are the pick spikes rounded
  without the part getting flat? For more bite instead: slow attack, fast release.
- Trap: a big distorted amp already compresses — add little or none. To round pick spikes on a DI,
  compress before the amp sim (fixes 4). Guitars masking the vocal: duck them from it (Chains).

**Acoustic guitar.** FET (pros 6/12) or digital; parallel is preferred in the fixes (10 fixes), because an
insert squashes the performance.
- Start insert: ratio ~3, fast attack, release ~100 ms, 3–5 dB. For sustain: parallel crushing, or a very
  low ratio (1.1–1.3:1). Ask: does it ring longer and sit steadier while the strum stays lively?
- Trap: pick noise and spikes — fast peak compression or a transient tool.

**Keys and synths.** Evidence thin (pros 21 keys, 10 synths; fixes 13). Digital most often.
- Start: low ratio (1.2–2.5); slow times (vari-mu, opto) to control a piano's decay; parallel for
  ring and sustain. Aim: 2–5 dB. Ask: does it sit and sustain without losing the playing?
- Pads and keys often get kick-keyed ducking instead (Chains). Lumpy velocities are a performance or
  MIDI fix, not a compressor job.

**Mix bus.** VCA, the SSL G bus type above all (pros 39/61, 29 of them SSL; fixes 26/53); vari-mu
(pros 10/61) or a gentle colour unit for warmth. Some pros avoid it (4/61).
- Start: ratio 2, attack 10–30 ms, release ~100 ms or auto, side-chain HPF 40–75 Hz.
- Aim: 1–3 dB (pros median 2, fixes median 3). Ask: does the mix hold together as one performance,
  without the kick softening or the chorus getting squashed?
- Insert it at the start of step 5 of the mix and mix into it (pros ≥3, fixes 5); in the listening
  rounds ask before changing the master bus (SKILL.md). Trap: it dulls kick and snare — longer attack, side-chain HPF, or kick and
  snare routed around it.

**Master.** Too few cases to set a rule (pros 6, fixes 3). Pros put a compressor there only for
self-mastered or approval mixes, at ≤1 dB, and remove it for mastering. Loudness is a limiter's job,
and only for a loud version the user asked for (`choosing/limiter.md`).

## By problem

| complaint or finding | what fixes it | attack / release logic |
|---|---|---|
| uneven level | compressor first (fixes 91/119), then rides (46) — `reamix ride`; for moderate variation ride rather than squash | split in the data: a slow, soft-knee or opto stage for phrases, a fast one for syllables; long release avoids artefacts. A very slow release at ~1.2:1 works as auto-volume |
| peaks jumping out | limiter (fixes 39/53) or clipper, not a compressor (14/53); several light ones beat one hard one at the end | fast attack and release; ~6 dB of fast peak limiting goes unnoticed |
| lacks punch | compressor (29/74, mostly drums) or a transient designer (27/74), equally; also EQ, saturation, replacement samples | slow attack 5–30 ms lets the hit through, release back before the next hit; for "punchy": 3–4:1, ~30 ms, ~100 ms |
| too spiky | transient designer (21/41) or limiter (12/41) first; compressor (11/41), clipper; high-band-only limiting for stick noise and string slaps | always fast attack; hard knee |
| lacks sustain | compressor (31/47), often parallel (16/47); delay or reverb if they do not cloud the mix | fastest attack, fast release (≥70 ms to avoid distortion), high or very low ratio: duck the hit, lift the tail |
| buried in the mix | EQ (32/83), saturation (22/83), automation (20/83) — `ride --vs-mix`; a compressor helps mostly on vocals (9/83) | if compressing, keep the level steady so it does not dip under |
| pumping (unwanted) | side-chain HPF, longer attack; route the ducked part (kick, vocal) around the bus compressor; ride | wanted pumping is the opposite: VCA, ~10 ms attack, fast release, set early and mixed into |

When the compressor cannot fix it: a kick whose sub varies by hit (dynamic EQ), erratic bass notes
(ride them), lumpy keyboard velocities (edit the MIDI), a flabby synth envelope (change the sound).

## Chains

- **In series.** Two light stages instead of one heavy one, mainly on lead vocal (pros 36/91, fixes
  12/79), also backing vocals, bass and mix bus. The order is split: pros wrote FET → opto 5 times and
  the reverse once; the fixes used slow → fast 6 times and fast → slow 5. The logic is the same either
  way: one fast stage catches syllables, one slow stage evens phrases, each doing a few dB. A limiter
  after the compressor on vocals or drums is common.
- **EQ before or after:** no settled order; cut the lows that should not drive it before it, or use its
  side-chain HPF (≥10). The rest is in `choosing/eq.md` (Chains).
- **Parallel.** A send to a bus with the compressor (`rx.send_add`) lets you EQ the return; the plugin's
  own mix control (ReaComp `Dry`, JS 1175 `Mix (%)`) or REAPER's Wet (%) on any plugin is quicker.
- **Side-chain ducking** with `rx.sidechain(src, dst, fx)`; a clean digital compressor is the usual tool.
  Kick → bass or sub for masking and pulse (pros ≈11, fixes 6), kick → pads, keys, acoustic; vocal →
  reverb and delay returns, guitars, backing parts; snare or kick → overheads/room to tighten spill.
  Amounts: 1–3 dB to glue, 4–6 dB to clear a kick or a delay. Dynamic EQ or multiband ducking only the
  clashing band (≥6) is the narrower alternative.

## Mistakes to avoid

- Sibilance raised by compression (≈29 fixes): de-esser (`choosing/dynamic-eq.md`), less compression,
  or a treble boost on the compressor's detector where the plugin has one.
- Noise, spill, breaths and hiss raised (≈21 fixes); parallel crushing lifts cymbals and hiss too.
  Keep it modest and ride instead.
- Bus or drum compression dulling kick and snare (≈19 fixes): see Drum bus and Mix bus.
- A threshold left where a preset put it: the compressor does nothing, or flattens the song's dynamics.
  Set the threshold on the loudest section and check the quiet ones.
- Heavy insert compression where automation, a hit-level tool or parallel sounds more natural
  (≈13 fixes: unnatural, suffocating, the performance squashed).
- Too-fast times on bass (distortion); 1 ms attack on snare (bite gone); even 10 ms blunted drums at
  8 dB GR — the deeper the GR, the more attack matters.
- Heavy final limiting (8 dB) that made the verses louder than the choruses.
- No fixed rule for attack and release, and no maximum amount: the tested "attack just lets the
  transient through" and "release ends before the next note" rules did not hold. Fast attack is
  settled only for spikes and sustain, slow attack only for punch; everything else is by ear.
- Gentle mix-bus compression for glue holds up in tests (~2–3 dB).
