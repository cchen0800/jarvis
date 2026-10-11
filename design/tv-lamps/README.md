# Lamps on the living room TV: a design

Chris, 2026-10-10: "we need a whole screen for the living room tv dedicated to
full complete control over all 6 [Govee bulbs] for the living room dual lamps,
design that".

**Built on 2026-10-11, in a different place.** Chris: "this should be in
lights for the living room as an expanded menu". So the real one is a menu
that the Lamps card opens on the TV's lights page, not a screen of its own.
`design/LAMPS.md`, "The Lamps menu on the TV", says how it works now.

This folder is the design. It is not the real screen, and nothing in it
reaches a light. Open `index.html` in a browser and press it: the arrow keys
move, Enter is OK. `both-lamps.png` and `top-bulbs.png` are two pictures of it.

It wears the TV app's own styles (`livingroom/public/style.css`) on the same
1920 x 1080 stage, and it moves by the TV app's own rule: an arrow goes to
the nearest button that way, and OK presses it. A remote press cannot be
held, so every control is a button. Nothing is dragged.

## The screen

- **Left, the picture.** Both lamps as they stand, the TV between them. A
  lamp is drawn in the colours its three bulbs wear, and each bulb shows its
  brightness. Each bulb is a button.
- **Right, the controls.** They set what is picked: power, brightness in ten
  steps with a finer step at each end, 36 colours (across is the colour,
  down is how pale), six whites, and the eight gradients.
- **Top right.** All on, All off, Back to apps.

## Picking

- The screen opens with both lamps picked, so one press sets all six bulbs.
- **OK on a bulb picks that bulb alone.** OK on another adds it. OK on a
  picked bulb lets it go. So any set of the six can be picked.
- **Left lamp, Both lamps, Right lamp** under the picture pick three, six or
  three, and start the picking over.
- A gradient is for a whole lamp. Every lamp with a bulb picked takes it,
  white at the bottom.

## What the real build needs

- **The TV app knows three lights today.** `livingroom/lights.mjs` lists the
  Arch lamp, the TV strip and the plug. It needs the six bulbs, the gradient
  command and "save as look", on the P3 and on the Mini's side of its link.
- **Each press travels P3, then Mini, then bulb.** The P3 opens a new ssh
  link to the Mini for every light command. That time is not measured yet.
  The picture on the TV changes at once; the lamp follows. If the link is
  slow, the fix is one link kept open, not faster presses.
- **A way in.** A Lamps chip on the TV's home row beside "Living room", and
  a card on the Living room page.
- **The P3's last step is Chris's.** The copy into the P3's live folder is
  one command he runs (see the memory note on the P3).

## Decided (Chris, 2026-10-11: "yes yes and no")

- 36 colours are enough on the TV. The phone's pad is for any colour.
- "Save as look" belongs here.
- The light shows get no row here.
- No chip on the home row. The way in is the Lamps card on the lights page.
