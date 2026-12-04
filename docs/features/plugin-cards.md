# Plugin cards

A card says what a plugin is and how to work it: its roles, how it sounds, its main controls with the exact
parameter names, where to start and where it is easy to go wrong. Cards hold facts about the plugin only;
the user's taste ("my vocal compressor", "never use") lives in their preferences.

Cards ship with reamix in `cards/`, one JSON file per plugin. A card is written once, ahead of time, in our
own words (from knowledge, the plugin's manual or, for JS, its source); nothing is copied from manuals.
On the user's machine the code checks a card's parameter names against the live plugin.

## Key

The file name is the card's id, computed from the name the catalog adds the plugin by
(`plugins.card_id`), the same on macOS and Windows and for every format of one plugin:

| `add` | id |
|---|---|
| `VST3:Pro-C 2 (FabFilter)`, `VST:FabFilter Pro-C 2 (FabFilter)`, `AU:FabFilter: Pro-C 2` | `fabfilter.pro-c-2` |
| `VST:ReaEQ (Cockos)` | `cockos.reaeq` |
| `JS:sstillwell/1175` | `js.sstillwell-1175` |
| `VST3:UADx 1176 FET Compressor (Universal Audio (UADx))` | `universal-audio-uadx.1176-fet-compressor` |

A channel layout at the end of the name is dropped: `C6 Stereo`, `C6 Mono`, `Doubler2 Mono/Stereo` and
`C6 (m->s)` share one card (Waves' layouts have the same parameters), and so do `FabFilter Micro` and
`FabFilter Micro (Mono)`.
A name that starts with the vendor, or with the vendor's line in parentheses (`UADx` of
`Universal Audio (UADx)`), loses that prefix. A plugin whose names differ between formats beyond that
lists the other ids in `aliases`.

## Fields

| Field | What |
|---|---|
| `schema` | format version, 1 |
| `id` | the key, equal to the file name |
| `plugin` | the `add` name of the format the card was checked against |
| `aliases` | other ids of the same plugin, usually empty |
| `checked` | `format`, `params` (count), `fingerprint`, `date`: what the names were checked against; null for a card written without the plugin at hand |
| `roles` | tasks the plugin is good for (vocabulary) |
| `type` | how it is built: `fet`, `opto`, `plate`, `fft`… (vocabulary) |
| `color` | one of `clean`, `subtle`, `colored`, `heavy` |
| `tone` | how it sounds (vocabulary), up to 4 |
| `era` | `vintage` or `modern`, or null |
| `speed` | dynamics only: `fast`, `slow`, `program-dependent`, `adjustable`; otherwise null |
| `emulates` | hardware it models (free text: `1176`, `LA-2A`), usually empty |
| `practical` | `latency`, `auto-gain`, `sidechain`, `gui-only-controls`… (vocabulary) |
| `sound` | how it sounds and when to reach for it, one or two sentences |
| `params` | the main controls, up to 15: `name` (exact), `p` (index, when the name is not unique), `does`, optional `options` (exact texts) |
| `meters` | parameters that are readouts, not controls (gain reduction, output level) |
| `sidechain` | how to switch on the external detector input: `{param, value}`, or null |
| `output` | how to match the level after the plugin: `{param, auto_gain}` (`auto_gain`: the parameter that switches it on, or null), or null |
| `start` | up to 3 starting points: `for` (a role), `set` (exact name → value as the plugin shows it), `aim` |
| `traps` | up to 5 ways to go wrong, most important first: optional `param`, `text`, `source` |
| `source` | where the card's knowledge came from |

The vocabulary and the limits are in `cards/vocabulary.json`; a test checks every card against them.
A parameter is referred to (`param`, `meters`, `start.set` keys) by its exact name, or by its index when
the name is not unique in the plugin: a number, and in `start.set` keys a string (`"11"`). REAPER adds
Bypass, Wet (mix, %) and Delta at the end of every plugin's list, so a plugin with its own Wet has two.
A name that is not valid UTF-8 in the plugin (JSFX written in an old code page: `Attack (µs)` in
loser/masterLimiter) reaches reamix with U+FFFD in place of the byte and cannot be matched back by name:
such a parameter is referred to by its index too.
Values in `start.set` are written the way `rx.fx_set` takes them: a number as the plugin displays it
(`"4.0"`, `"-18.0"`), or the exact option text of a switch.

## Reading

Cards are read from `cards/` and from the user's `~/.reamix/cards/`; a user file with the same id replaces
the shipped card. A card is also found by any id in its `aliases` (`src/reamix/cards.py`).

- `reamix fx <track> <plugin>` (default view and `--all`) finds the card from the plugin's own name
  (`fx_name`, so a renamed plugin keeps its card; a JS plugin by its file path, the `fx_ident`) and prints,
  between the header and the parameters: the header line `card <id> · roles · type · color · tone`, every
  trap (`! Param: text`), every starting point (`start <role>: Param=value, … — aim`) and one line with
  sidechain, output, auto gain and meters. A parameter referred to by index is shown with its live name,
  `Wet (#11)`. A plugin without a card gets one line in the default view: read the names with `--all`.
- `reamix plugins find <words>` matches card roles, type, color, tone and emulates too; a plugin with a card
  shows its `roles · color · tone` and comes before one without at equal recency.
- `reamix plugins card <id or words>` prints one card whole: by its id, else the first catalog match that
  has a card, else the first card whose id, name or tags hold every word.

A card written without the plugin at hand (`checked` null, `source` without "live") names its parameters
as the documentation does; `reamix fx` then lists the card's names the live plugin does not have, and so
does a checked card whose fingerprint no longer matches.

`checked.fingerprint` is the first 12 hex digits of the SHA-1 of all parameter names, in order, joined
with `\n`. When the live plugin's fingerprint differs, the plugin changed and the card's names are rechecked.

## Where the cards come from

| Cards | Source of the knowledge | Names checked against |
|---|---|---|
| stock REAPER plugins (`cockos.*`, `js.*`) | knowledge, REAPER's documentation, the JSFX source | REAPER 7.84 |
| Universal Audio UADx (`universal-audio-uadx.*`) | UA's official manuals ([help.uaudio.com](https://help.uaudio.com), "UAD Plug-In Manuals"), knowledge | REAPER 7.84 with UAD Spark |
| Waves (`waves.*`) | Waves' official manuals (PDFs listed in waves.com's manuals sitemap, `assets.wavescdn.com/pdf/plugins/`), knowledge; REDD.17, REDD.37.51 and TG Meter Bridge have no published manual | REAPER 7.84, WaveShell 17.1 (VST3) |
| iZotope (`izotope.*`), Exponential Audio (`exponential-audio.*`) | iZotope's manuals (docs.izotope.com and the older ones on its S3, saved by the owner), knowledge; one card per version, the version being in the plugin's name | not checked: written without the plugins (`checked` null) |
| FabFilter (`fabfilter.*`) | FabFilter's official manuals (fabfilter.com help and PDFs), knowledge | REAPER 7.84, VST3 (Micro: VST) |
| Other third-party plugins (Soundtoys, Kush Audio, oeksound, Sly-Fi, Styx Audio, Newfangled, Tone Projects, Sage Audio, UnitedPlugins, XLN Audio, Xfer, Arturia, Native Instruments, Splice; UADx and Waves instruments) | the vendors' official manuals and product pages, knowledge | REAPER 7.84, VST3 (a few AU-only: Kush Electra) |

Manuals are read to write a card and are not kept: the card says it in its own words. The live
parameter lists are in `tests/data/live_params.json`: per plugin its parameter count, fingerprint, names by
index and the texts of its stepped values. VST3 plugins expose thousands of `MIDI CC n|m` parameters
(UADx: about 2080 of a plugin's 2090), and Waves VST3 a block of ~130 MIDI controller parameters
(`Pitch Bend` … `Poly Mode On`), FabFilter VST3 a block of 130 parameters named `MIDI CC` (with three
`Internal`, `Pitch Bend` and `Channel Pressure` among them); the fixture leaves the controller names out
(FabFilter: only the `MIDI CC` ones) and keeps switch texts only for switches of up to 40 positions (not
FabFilter's MIDI controller numbers and modulation slot lists); the count and the fingerprint include them.
Every starting point of the FabFilter cards was applied with `rx.fx_set` to a fresh instance and read back.

