# 0023: The character's head is an anime portrait drawn by an image model

Status: superseded by ADR-0028 (2026-12-30), accepted 2026-12-25. Extends ADR-0021 and ADR-0022, whose realistic head stays for those who prefer it.
ADR-0025 replaces how the photo is bent.

## Context

The realistic head of ADR-0022 has the user's proportions, but close to a photo every small error looks wrong. The user asked for
something cute, in anime style, that friends still recognise at once, and that any user gets from one or two photos without rounds
of correction. A caricature that we drew ourselves from measured features was cute, but it could have been anyone.

## Decision

**An image model draws the head, on the user's computer.** `scripts/portrait.py` runs FLUX.2 [klein] 4B, with mflux on Apple
silicon and OpenVINO elsewhere. It draws four portraits, and the user picks the one that is them.

| | FLUX.2 [klein] 4B | Drawn from measurements | A style model (AnimeGAN, DCT-Net) | A web service |
|---|---|---|---|---|
| Resembles the user | Yes | Hardly | Little: every face gets the same one | Yes |
| Photo stays private | Yes | Yes | Yes | Leaves the computer |
| Licence | Apache-2.0 | Ours | Often not for commercial use | Terms of the service |
| Needs | 5 GB of disk, 11 GB of memory | Nothing | Little | A key, money |

**The photo is bent before it is drawn.** The model keeps the proportions it is given and changes only the style. So the face model of
ADR-0022 says what is unusual about the face, and the photo gets more of that, larger eyes and a bigger head. Asking for it in words
did not work.

**The same model makes it talk.** It redraws the chosen portrait with shut eyes and three mouths, and leaves the rest as it was.
`assets/head-anime.js` lays the portrait on a relief, which can turn, and shows the patch the voice asks for. A separate animation
model (Talking Head Anime 3) moved narrow eyes and small mouths too little, and its weights need a credit in every video.

**The body stays three-dimensional**, because it has to point.

## Consequences

- A page grows by about 60 kB.
- A page carries a drawing of a recognisable face, but no pixel of the photo. The guide says so before the user chooses.
- Without a graphics card, four portraits take about 6 minutes on four cores, and making one talk 9 more.
- The head turns by about 35 degrees at most: there is no drawing of its side.
- Between sentences the portrait smiles as it was drawn, whatever the photo does. It has one hairstyle and one pair of glasses until it is drawn again.
- `style` is gone from the look: the head itself says what it is. The version in `head.json` is 3.
