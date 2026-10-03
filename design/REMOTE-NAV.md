# Picking a title from the phone: audit and plan

Written 2026-10-03. Nothing is built yet. The page with the demo and the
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

Not tested: Netflix signed in, Hulu, HBO Max, Disney+. They need a sign-in.
The test browser has none, and neither TV was touched.

Other facts found:

- **Reading the page is cheap.** All 680 titles with row names and poster addresses: 3 ms, 190 KB as JSON (58 KB for the first 12 of each row).
- **Posters load on a phone.** Netflix's poster address answered with no sign-in and a foreign referer. YouTube's thumbnails did too (`i.ytimg.com/vi/<id>/mqdefault.jpg`).
- **Netflix's public tiles have no `<img>`.** The poster is a CSS background. A finder that looks only for `<img>` finds nothing there.
- **YouTube has a TV version made for arrow keys.** `youtube.com/tv` sends its TV app to a TV user agent, and a redirect notice to a desktop one. In the bedroom TV's browser engine on the laptop (`PROBE_UA=... panel_probe`), its welcome screen loaded and a real Down press moved YouTube's own highlight. Not tested: signing in, or playing a video.
- **A real click where the ring sits opens the title.** Checked in the bedroom TV's browser engine on Netflix's public page: the tile was scrolled to the middle, one real click at that spot landed on the title's page.

## The signed-in sites, from public sources

Not seen by me. The HBO Max line is from its own help page, which I read on
2026-10-03. The rest is from a research pass over other people's add-on
scripts for these sites.

- **HBO Max says arrows already work.** Its help page (help.hbomax.com/au-en/answer/detail/000002553): "Press Tab or the Arrow keys to move between items. Press Spacebar to choose the selected item. Press Enter to activate links." Both rooms can send `tab` and `space` (`PANEL_KEYS`), but the phone's Arrows pad has no button for either. Try this before writing any rule for HBO Max.
- **Netflix opens a details window** on a tile click, and a tile grows when the pointer rests on it. Netflix has tested a new page layout since June 2026, so a rule must cover two layouts. New-layout markers reported: `a[data-uia="standard-card"]`, `a[data-uia="progress-card"]`, rows under `[data-uia="browse-page-sections"] section` with an `h2`, `[data-uia="carousel-scroller"]`. The old `.slider-item` and `.title-card` are going away.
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

**Recommendation:** engine, then A, then B. A repairs the Arrows pad
everywhere at once. B reuses everything A built.

## Build order

1. Check Netflix, Hulu and HBO Max signed in (read-only, about 10 minutes). Needs Chris: either his OK to open them on a TV, or a sign-in in the test browser.
2. Write `tvos/tiles.js`, with tests on saved copies of real pages.
3. Wire both rooms. Bedroom: `tvos/bridge.js` sends the script like the video script. BurseStage already runs whatever script rides with a media act (`mediaScript` in `BrowserPanel.swift`), so it needs no rebuild. Living room: `livingroom/browser.mjs`, and copy the file to the P3's `public/`.
4. Phone, Fix A: arrows and swipes move the ring, OK opens.
5. Phone, Fix B: a List face with rows and posters.
6. Site rules for Netflix, Hulu, HBO Max, then the rest, each proven on a real TV.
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
