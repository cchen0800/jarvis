# Picking a title from the phone: audit and plan

Written 2026-10-03, with a check on the real bedroom TV the same day. Step 1
of the build order (HBO Max) is built on branch
`claude/streaming-remote-nav-audit-3aa617`. It is not pushed, so it is on
neither TV. The rest is not built. The page with the demo and the
tables is https://claude.ai/artifact/7nxDKePMvyeQS3am1DqfP3.

Chris asked for an audit of how every remote picks a show inside Netflix,
HBO Max and Hulu, and for one of two fixes: a highlight that moves from tile
to tile with arrow keys (like a Fire TV), or a list on the phone of what is
on the TV, where a tap picks.

## What is true today

Inside an app the remote is only a mouse. The apps are the services' desktop
websites, and those are built for a mouse.

- **Pointer** (every app starts here): works on every site. You aim at a small tile from the couch. A row's "more" arrow shows only under the pointer.
- **Arrows:** sends the raw arrow keys and Enter (`PANEL_KEYS` in `homectl/tvos.py`, `keys` in `livingroom/browser.mjs`). The sites ignore them: Down scrolls 20 to 40 pixels, and Left, Right and OK do nothing.
- **Picture:** one photo of the TV, and a tap clicks that spot. Good for a profile picker. Each tap needs a new photo.
- **Search and Ask Jarvis:** open the app's own search page (15 apps have one). You still pick the result with the pointer.
- **Siri, Lock Screen buttons, share sheet:** open an app or a link. They cannot pick a title.
- **Number badges** (`HINTS_JS` in `homectl/browse.py`): a number on every clickable thing, made for the voice assistant. The phone has no button for it.
- **TV home screen:** arrows already move the highlight to the nearest tile (`moveFocus` in `tvos/os.js`). This is the behaviour to copy into the apps.

The iPhone app and the P3's own Wi-Fi remote page send the same presses.

## What was tested, 2026-10-03

A tile finder with no site rules (`tools/panel_probe/tiles_probe.js`), run in
a desktop browser at the TV's page size (1536 by 864), then real arrow keys.
`panel_probe` now takes `PROBE_UA` (the browser name the site sees) and the
key steps `left`, `right`, `up`, `down` and `enter`.

| Site | Arrow keys | Tiles found | Rows named | Note |
|---|---|---|---|---|
| Netflix, public movies page | Down 40 px, the rest nothing | 680 in 17 rows | 17 of 17 | Ring test passed: 14 moves in 63 ms |
| Tubi | Down about 19 px, the rest nothing | 42 in 5 rows | 0 of 5 | Ring walked off the screen: rows slide with a CSS transform |
| Prime Video | Down about 25 px, the rest nothing | 13 in 2 rows | 1 of 2 | More rows load only as the page scrolls |
| Apple TV | Nothing (a sign-up sheet held the keys) | 51 in 7 rows | 0 of 7 | The page scrolls inside a box, not the window |
| YouTube results | Not pressed | 2 videos, 7 ads | n/a | Ads come first; `browse.py` already has an ad rule |

Not tested on the laptop: the signed-in pages. The test browser has no
sign-ins. Netflix and HBO Max were then checked on the bedroom TV (next
section). Disney+ is still not tested.

Other facts found:

- **Reading the page is cheap.** All 680 titles with row names and poster addresses: 3 ms, 190 KB as JSON (58 KB for the first 12 of each row).
- **Posters load on a phone.** Netflix's poster address answered with no sign-in and a foreign referer. YouTube's thumbnails did too (`i.ytimg.com/vi/<id>/mqdefault.jpg`).
- **Netflix's public tiles have no `<img>`.** The poster is a CSS background. A finder that looks only for `<img>` finds nothing there.
- **YouTube has a TV version made for arrow keys.** `youtube.com/tv` sends its TV app to a TV user agent, and a redirect notice to a desktop one. In the bedroom TV's browser engine on the laptop (`PROBE_UA=... panel_probe`), its welcome screen loaded and a real Down press moved YouTube's own highlight. Not tested: signing in, or playing a video.
- **A real click where the ring sits opens the title.** Checked in the bedroom TV's browser engine on Netflix's public page: the tile was scrolled to the middle, one real click at that spot landed on the title's page.

## On the real bedroom TV, signed in, 2026-10-03

Chris said to go ahead while he was away. The TV was on, on the Mini, with
the screensaver up. Nothing played, each page was silenced, and the TV's
power, input and volume were not touched. It is back on its screensaver.

**Netflix** (signed in, the new page layout):

- **Profile picker first** ("Who's watching?"). Two Rights moved nothing. A real click on the profile worked.
- **Arrows on Home:** eight Downs moved the page 126 px. Nothing was selected.
- **Cards:** `a[data-uia="standard-card"]` 55, `a[data-uia="progress-card"]` 11 (Continue Watching), 7 `[data-uia="carousel-scroller"]`, 9 sections under `[data-uia="browse-page-sections"]`. The old markers (`.slider-item`, `.title-card`, `.lolomoRow`, `a[href^="/watch/"]`) match nothing.
- **Names:** every card has one (its `aria-label`; its inner text is empty). Row names are headings ("Continue Watching for Christopher", "New on Netflix").
- **Links:** every card is `/browse?jbv=<id>`, which opens the details window, not the player.
- **Rows do not follow `scrollIntoView`.** An off-screen card stayed at x = 1.54 screens. One real click on the row's own Next arrow (right edge, x 0.96 to 0.98) brought it to x = 0.60.
- **A real click on a card** opened `.previewModal--container` (Play, add to list, like, 74 things to press). No film played. The phone's Back closed it and the page kept its place.
- **A preview opens under a resting pointer:** a box about four times a card's size sat where the pointer was left.
- **The first screen is a banner.** The first row starts at the bottom edge.

**HBO Max** (signed in, no profile picker):

- **It has its own highlight, moved by arrow keys.** With nothing selected the arrows do nothing. After Tab the page has a selected item, and then Down went from the banner to the first card of the first row, Right moved card to card, ten Rights along a row stayed on screen (the row slid by itself), and Down went to the next row. The ring is white and easy to see.
- **OK (Enter) on a card** opened `/show/<uuid>`. No film played. Back returned to Home at the same place.
- **Cards** are links, `/show/<uuid>` and `/movie/<uuid>`. Rows are named. The page is 14,028 px tall and loads rows as it scrolls.
- **So HBO Max needs no script for Fix A.** The Arrows pad must send a Tab before the first arrow when nothing is selected. I reached the first row with six Tabs and a Down; one Tab then Down is not tried.

**Hulu:** signed out on the bedroom TV. It landed on `hulu.com/welcome`. Not tested.

**Timing, measured on the Mini itself:** one key press through the remote's own path took 67, 69, 146, 70 and 161 ms. One page query (`/stage/dom`) took 5 to 8 ms. A ring moved by a script is quicker than a real key.

**How to run this again without taking the TV:** `POST /tv/show {"kind":"panel","src":URL,"x":0,"y":0,"w":1,"h":1,"wake":false}` opens the page and leaves the TV's power and input alone. Then `POST /stage/silence {"on":true}`, `GET /stage/panel-text?full=1` (every clickable thing with its name, link and box), `POST /stage/dom {"selector":...}` (count and boxes; `:focus` tells what the page has selected), `GET /tvos/api/shot`, and presses through `POST /tvos/api/actions`. `{"type":"ambient"}` puts the screensaver back. The panel closes itself 60 seconds after the last act.

## Still from public sources only

Not seen by me. The HBO Max line is from its own help page, which I read on
2026-10-03. The rest is from a research pass over other people's add-on
scripts for these sites.

- **HBO Max's help page** (help.hbomax.com/au-en/answer/detail/000002553) says "Press Tab or the Arrow keys to move between items. Press Spacebar to choose the selected item. Press Enter to activate links." The bedroom TV confirmed it (above).
- **Netflix has tested a new page layout since June 2026.** Chris's account is on the new one. Another profile or the living room could still get the old one (`.slider-item`, `.title-card`).
- **Disney+:** `a[data-testid='set-item']`, title in `aria-label`. **Prime Video:** `article[data-testid="card"]`, link `a[href*="/detail/"]`. **HBO Max:** `a[class*='StyledTileLinkNormal-']`. All reported, none checked.
- **Hulu:** nothing current found. It needs a look at the real page.
- **Where the markers come from:** github.com/Dreamlinerm/Netflix-Prime-Auto-Skip (tile and title rules for six services, kept current).

## Other findings from the research pass

- **YouTube's TV version is in real use.** VacuumTube (github.com/shy1132/VacuumTube) and others run `youtube.com/tv` with a TV user agent on every request. Sign-in works with a code typed on a phone. Once signed in, the YouTube phone app can link to that TV and pick videos for it. No report found of the trick being blocked or an account banned.
- **Chrome still has a built-in arrow-key mode** behind the start-up flag `--enable-spatial-navigation`. One line in `livingroom/browser.mjs` to try. How it behaves on these sites is unknown. The bedroom's WebKit has no way to turn its own version on from a WKWebView that was found.
- **An open library does the "nearest tile" rule:** github.com/bbc/lrud-spatial (Apache-2.0), one function by box geometry. Our own `moveFocus` already runs on both TVs, so keep ours and read theirs for edge cases.
- **A click made by a script is not a real click.** The browser may then refuse full screen or sound. Open a tile with the real click both rooms already have, or by its link.
- **Netflix's terms (updated 2026-04-10) forbid inserting code and automated access.** Read on the page itself. `tvos/media.js` already runs inside Netflix. No report found of an account flagged for a personal script. Chris decides.
- **Keep the pointer off the tiles while the ring is in use**, so Netflix's grow-on-hover previews stay shut.

## The two fixes share one engine

One script inside the app's page, run the way `tvos/media.js` already runs in
both rooms. It answers four requests: list the tiles, move the ring, open a
tile, go back.

- **Fix A, a ring on the TV moved by arrows.** Works on every page (profile picker, details window, Play button), needs no pictures, reuses `moveFocus`. Weak spot: rows that slide with a transform need a per-site rule that presses the row's own Next arrow.
- **Fix B, the TV's tiles as a list on the phone.** Fastest for a long row. A tile is a link, so the TV can go straight to it even when it is off the screen. Weak spot: needs good row names and posters per site, and sites that load rows on scroll need the phone's scroll to move the TV.

**Recommendation:** use a site's own keys where it has them, and the ring
where it does not. HBO Max first (no script, only a Tab). Then the engine and
A for Netflix and the rest. Then B, which reuses everything A built.

## Build order

1. **Built, not deployed.** HBO Max with no script: when an arrow selects nothing, the room presses Tab once, and HBO Max opens on Arrows. See "Step 1 as built" below.
2. Write `tvos/tiles.js`, with tests on saved copies of real pages. Netflix's rule first: its cards, its row arrow, its details window, its profile picker.
3. Wire both rooms. Bedroom: `tvos/bridge.js` sends the script like the video script. BurseStage already runs whatever script rides with a media act (`mediaScript` in `BrowserPanel.swift`), so it needs no rebuild. Living room: `livingroom/browser.mjs`, and copy the file to the P3's `public/`.
4. Phone, Fix A: arrows and swipes move the ring, OK opens.
5. Phone, Fix B: a List face with rows and posters.
6. Hulu (Chris must sign it in on the bedroom TV first) and the rest, each proven on a real TV.
7. Try YouTube's TV version as its own small experiment.

## Traps to remember

- **`server._act_result` drops fields it does not know.** The tile list must be added there. Prove the chain with `tools/remote_real.py`, not the pretend TV.
- **Raw arrow keys must stay.** 2048 and other pages need them. When the script finds no tiles, the phone falls back to the pointer and the raw keys.
- **Open with a real click or a link, not `element.click()`.** The Picture pad's click (`click` with x and y) is already a real mouse click in both rooms.
- **A press costs one trip to the TV:** about 20 ms on home Wi-Fi, 100 to 260 ms through the public door. The ring move itself is about 5 ms.

## Also recommended

- Swipe on the pad to move the ring (one swipe, one step; hold to repeat; tap is OK), so Chris never looks down for an arrow button.
- Start each app on Arrows once the ring works. Today each app starts on Pointer (Chris, 2026-10-02) because arrows did nothing.
- Keep the ring inside an open details window, and let Back close it.
- Show search results as the phone list: type, tap, done.
- One short check per site that counts tiles, to catch a site changing its page.

## Step 1 as built (HBO Max), 2026-10-03

The plan said "a Tab before the first arrow". A second look at the real TV
changed it to "the arrow first, then a Tab only if nothing got selected":

- **After Back, HBO Max puts its ring back by itself** on the first arrow. A Tab first would have moved it to the menu button.
- **A title page opens with its `<main>` selected,** which is not a thing to press. One Tab from there lands on the Watch button.
- **A fresh Home page:** the Tab lands on a small "Skip to Main Content" link (top left). Down goes to the menu button, Down again to the banner, and Down again to the first row.

How it works:

- **`"arrows": true`** on an app in `tvos/apps.json` (HBO Max only today).
- **Bedroom:** `Remote._wake_highlight` in `homectl/tvos.py`. After an arrow it asks the page what is selected (`server._tvos_selected`, the `:focus` selector, 5 to 8 ms). Nothing, or a tag that is not a link, button or field: one `tab`. One Tab for a page until the page is seen with something selected, or after a click or OK. No Tab over a playing film.
- **Living room:** the same rule, `wakeHighlight` in `livingroom/server.mjs` and `selected()` in `livingroom/browser.mjs`.
- **Phone:** an app with `arrows` opens on the Arrows pad, in a room whose status lists the `arrows` feature (`padForApp` in `web/remote.js`).
- **TV app:** `tabFocusesLinks` in `BrowserPanel.swift`, so Tab stops on links and buttons whatever the Mac's "Keyboard navigation" setting is. The Mini has that setting on and a laptop has it off, where the waking Tab selected nothing.

A limit to know, true until 2026-10-04: the room's question only saw the
selection while the TV app's window had the keyboard. The TV app now answers
from the page's own record, so the question works in any window.

Changed on 2026-10-04, after the bedroom TV showed dead arrows: "one Tab for
a page" was kept by the page's address, so HBO Max closed and opened again
got no Tab, and neither did a page whose Tab went in while it was loading.
A page with nothing selected now always gets its Tab (after a second look
0.12 s later, so a page between two tiles keeps its place). One Tab for a
page holds only while a thing that is no tile is selected.

Proof: `tests/test_the_arrows_wake_the_apps_own_highlight.py` (20 tests),
`livingroom/test/server.test.mjs`, and `tools/remote_real.py --phone` (71
checks on the real server and the real TV app in a window, with a page of
tiles that behaves like HBO Max).

## Step 1 on the real bedroom TV, 2026-10-03 17:45

Pushed as `7a7d154` and live on the Mini. HBO Max was opened the way the
phone opens it, with its sound off, and nothing was played. After each press
the page was asked what it had selected.

- **Fresh Home page:** nothing selected. Down: "Skip to Main Content". Down: the menu button. Down: the banner. Down: the first tile of the first row.
- **In the rows:** Right moves tile to tile, Down goes to the next row, and the page scrolls by itself. HBO Max's white ring shows on the TV.
- **OK on a tile** opens the title's page. Down there selects the Resume button (not pressed).
- **Back** returns to the rows with nothing selected. The first arrow puts the ring back on the tile that was open, with no Tab.
- **The phone page** is told that HBO Max takes arrows, and the room lists the `arrows` feature.

One fault found, fixed in the next commit (not yet on the TV when this was
written): OK on "Skip to Main Content" selects the whole page, and the
arrows did nothing after it, because the one Tab for that page was spent.
OK now resets that, like a click. A Tab sent by hand from that spot landed
on the banner, and the arrows worked again.

A fresh page cost three presses of Down before the first row. Built on
2026-10-04: when the waking Tab lands on a link that says "Skip to", the
room presses OK and one more Tab, which lands on the banner
(`SKIP_LINK` in `homectl/tvos.py`, the same in `livingroom/server.mjs`).
Proven on the page of tiles in `tools/remote_real.py`, which now behaves
like HBO Max's fresh page. Not yet pressed on HBO Max itself.

The living room does not have it yet. Copy `livingroom/browser.mjs`,
`livingroom/server.mjs` and `tvos/apps.json` to the P3 and restart it with
`restart-jarvis-livingroom.ps1`. Until then the living room lists no
`arrows` feature and HBO Max opens on Pointer there, as before.
