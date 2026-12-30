# 0027: The character can be one of 30 ready-made ones

Status: accepted (2026-12-26). Extends ADR-0021, which rejected loading a model. Portraits and looks stay.

## Context

The first user found the portrait of ADR-0023 too flat, and its tongue strange when it spoke. A drawing on a relief can't be more:
seen from the side there is nothing, and every mouth is a picture. Three attempts at a better head did not satisfy them either.
Then they saw ready-made ones. A natural human who resembled them felt uncomfortable once he moved. Among 30 animated
characters they had their pick at once.

## Decision

**A user can pick a character that comes as a 3D file.** Setup shows 30, talking and pointing; Claude suggests three, and the user says
a number. `assets/character-ready.js` gives the file the joints of the built body, so pointing, talking and filming are the same code.

| | Animated characters (100Avatars) | Natural humans (VALID) | Anime people (VRoid) | Bought cartoon people |
|---|---|---|---|---|
| In motion | Charming | Uncomfortable | Not liked | Not tried |
| Resembles the user | No | Somewhat | No | No |
| Licence | CC0 | MIT | Differs per file | Not in a page that is shared |
| The file | 1 to 9 MB | 2 MB | Up to 20 MB | Unknown |

ADR-0021 rejected a model for its size, its licence and because it resembled nobody. CC0 settles the licence. The size and the
missing likeness are the price, and the user decides whether to pay it.

**No realistic humans.** Being nearly right is what made one uncomfortable, so the list has none.

**Files are downloaded when picked, and checked.** The repository has the list, a picture and a film: 1.3 MB instead of 129. A page carries
the file, so its hash must be that of the file whose licence was read.

**VRM is the only format.** It names bones and mouth shapes the same way in every file, so users can bring their own.

**It stands beside the look in the settings, not in it.** Making a portrait takes minutes, so trying a character must not lose it.
An older version of the plugin ignores the entry and shows the look.

## Consequences

- `assets/vrm.min.js` brings a second three.js of 1 MB, only into pages with such a character: the loaders need parts that the
  subset in `three.min.js` leaves out.
- Some of their arms are longer than the built ones, so the canvas is half as large again (`REACH`). A pointing arm can pass in front of the figure for a moment.
- A wide one is made smaller until it fits the place kept clear for the character, so subtitles never run over it. The widest end up at
  about half the height of the others. Giving them more room instead would have made the scene smaller and moved it once the file has loaded.
- The file loads after the page opens. Filming waits for `__character.ready`; in a tour the character appears a moment later.
- The numbers are what users say, so a new character goes at the end, and `tools/film-choices.py` films the picture and film again.
