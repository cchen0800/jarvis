# Jarvis TV OS

Both rooms share `apps.json`, and **the public site is the remote**: since
2026-10-01 `https://jarvis.leveragedxlabs.com` opens straight onto the phone
remote (`web/remote.html` on the Mini). A room button at its top switches
between the bedroom and the living room, and `/living-room/` opens it on the
living room. The living room's TV is reached through the Mini's gateway to the
P3. The old phone panel keeps `/app` for what the remote does not do yet (the
camera, settings, money). Pick an app on the home screen, and it fills that
room's TV and plays there.
Chris chose this on 2026-09-30: everything plays inside Jarvis. For a Fire TV
app on the bedroom TV, use the Fire TV's own remote.

The look comes from the design handoff `design_handoff_livingroom` (Living
Room TV, Phone Remote, Standby), built on the phone-v2 colours.

## What is in this folder

- `apps.json`: the one list of apps (30 services), with each tile's colours and, where the app has one, its search page (`search`, with `{q}` for the words). Both rooms read it.
- `home.html`: the TV. It has three screens: the home screen, the lights screen and More services. Both rooms have a screensaver.
- `fx.js`: the intercom and the effects, drawn and played on a TV. Both rooms run this one file.
- `os.js`, `os.css`: the code and style for `home.html`. The remote half of `os.js` is old code that no page loads now.
- `fonts/`: Geist, stored here so the P3 needs no internet to show it.

## The TV screens

- **Home:** the Minimal layout since 2026-10-02 (the 3x3 grid is gone). The room's wallpaper photo, still, behind a small clock with the date and weather. Light buttons at the top right (Up to reach them, OK to switch one). One row of apps along the bottom: the last apps first (they open where they were left), then the rest, then More services. Back or Down starts the screensaver.
- **Lights** (both rooms since 2026-10-01): a row of looks, then one card for each light, with a big brightness number, a slider and five colours. The bedroom's three lights are named the way Chris says them (Lamp, Light bars, TV backlight). The living room's IKEA lamp is a plug, so it only switches.
- **More services:** the other 21 apps, in four groups: more movies and shows, free, live TV and sports, music.
- **Screensaver:** after 5 minutes with no remote press. It is `standby.js` and `standby.css`, the same files in both rooms. A full-screen scene changes every 3 minutes: flowing light, aurora, night sky, or a Bing or Wallhaven photo. The clock (Anton) sits top left. Up to four cards lie in one line along the bottom, each one tile of a five-by-five grid of the screen: weather, Now Playing (when Spotify plays), the lights, and one headline at a time with its picture.
  - **The headlines are a gag on purpose.** Two of the five stories are from The Onion, shown under a serious paper's name (Chris, 2026-10-01). The Onion feed (`dashboard.onion`) never joins `NEWS_FEEDS`, so the briefing never reads satire as news, and crude titles are skipped because guests see the TV.
  - **Remote:** left and right change the scene and keep it; up and down hide and show the cards. Any other key, a click or (in the bedroom) the pointer wakes it, and the waking press never opens an app.
  - **Coming up and going away** (since 2026-10-04) is one move in two directions, and the clock is its hinge. The home screen's small clock and the screensaver's big clock are the same clock, at the same top left corner. Coming up takes a little over two seconds: the picture dissolves over the home screen and settles from a touch closer, the clock grows, and the cards rise one after another. A wake takes one second: the cards drop, the picture swells past and dissolves off the home screen, and the clock shrinks onto the home clock. The home screen takes presses from the first moment of a wake.
    - `standby.js` runs all of it for both rooms. Each page only says where its clock is, which parts sit beside it, and what the home screen is as one thing: `mount({home: () => ({clock, parts, whole})})`.
    - **The home screen holds still as the screensaver comes up** (since 2026-10-05; Chris: "the tiles, they don't stay put"). Its apps, its lights and its wallpaper are never moved or faded then: the picture dissolves over them and off them. Only the parts beside the home clock (AM, the date) fade, because the big clock grows through their place. The first version sank the apps one by one in a third of a second, and on a TV that draws 30 pictures a second that read as a flicker before the move.
    - **On a wake, the row of apps rises into place** (since 2026-10-26; Chris: "beautiful frame motion animations when i hit wake on both the tv and the remote"). Each page names its row (`rise` in its `homeParts`). The tiles start 0.22 s after the press, take 0.82 s each, 0.06 s apart, with a soft start, and at most ten move. Coming up, the row still holds still. Checked in the bedroom TV's engine with `tools/panel_probe/screensaver-rise.json` on `tests/fixtures/pages/standby-home.html?rise`.
    - **Under a picture that is see-through** the home screen fades as one thing (`whole`), in its place, because such a picture cannot cover it. Under a solid picture it is never faded: two fades at once would dip to black.
    - **The two clocks must be the same picture** when one takes over from the other, or the time jumps. Three things keep them so.
      - The width of a digit's cell is written down for each clock font (`CELLS` in `standby.js`), not measured on the TV. A measure taken before the font had loaded gave cells for the stand-in font, and they stayed until the page restarted (1 start in 5 in the bedroom TV's engine). A test measures every font against the list.
      - The big clock's shadow is the home clock's shadow, made larger by the same amount as the clock.
      - A home clock that still does not match (another font, another count of digits) is not stood in for. The big clock then fades in by itself.
    - Every part of a move starts at the same moment (since 2026-10-05). On the bedroom TV the first version looked jagged: a part that waited its turn with a delay started a frame or two late and jumped, and the move ran while the first picture was still being drawn. Now a part's wait is inside its own frames, and all parts hold on the first frame until it is on the screen. Do not give a part a `delay`.
    - Both ends of every part's move are written down (since 2026-10-05). The bedroom TV's engine gets a frame it must work out wrong when the part's style changes on the way: the part stops where it is and jumps at the end. The row of cards is switched on just before its turn, so each card popped in. Do not leave a first or last frame out.
    - No curve starts at full speed. At 30 pictures a second a move that is off at once covers a sixth of its way in two pictures, and that reads as a jump.
    - The home clock is drawn in the screensaver's digit cells (`JarvisStandby.digits(node, text)`), and it turns over on the minute itself, so both clocks say the same minute and no digit changes at the press.
    - The home wallpaper does not change in the three seconds after the screensaver starts or goes (bedroom). A new picture waits for the end of the move.
    - A designed theme (`design/screensavers`, 51 onward are alive: the scene carries the news and the real weather) keeps running under the home screen after a wake, for continuity. `standby.js` keeps its frame in a layer under the page (`.jsb-under`); the page goes see-through where the wallpaper was (`body.under`), and the lights and More screens stay opaque. An app over the home screen pauses it (`saver.pause`).
    - Since 2026-10-09 every screensaver stays under the home screen after a wake, not only a theme (Chris: "themes match when the screen is unlocked"). Smiski, Flow, Aurora, Outside and Photos drop behind the page (`.jsb.low`, then `.jsb.rested` with the clock and cards gone) and keep playing; the home screen fades in over the same picture. While a theme runs under the home screen, the home clock and date wear that theme's type (`html.jsb-typed`, `--theme-*`): frame.js tells the page the font of the theme's `[data-clock]` and `[data-date]`. The page tells the Mini what rests under it (`under` in `/standby/state`), so the phone wears the same picture.
    - **A theme may write "For you" itself, flat** (since 2026-10-27). Chris: "I don't want any boxes. I want it to be all flat against the screen and make all themes like that from now on." A theme that says `data-for-you="own"` on its frame.js tag gets the lines in its room data (`forYou` in `room()`, up to three `{kind, title, body}`, with the weather line left out when the days show), and the TV keeps its panel away (`ownForYou`). It draws them in Geist, straight on its picture. Every new theme does this; 99 Clay clock is the first. The old themes keep the panel below until Chris asks.
    - **"For you", the one side panel** (since 2026-10-12, the old themes). At most three lines Jarvis would say unasked stand in a panel at the top right of every screensaver, a scene or a theme. Down puts it away with the cards. The same day there were two more panels, a forecast and a News list, and Chris took them out: "there's like two news for a lot of them", "i want the weather integrated with every theme and not covering up stuff", "Ensure no redundancy". So the weather and the news are never in a panel.
      - **The days to come are part of the weather, everywhere.** A scene of ours shows the next four days inside its weather card (`drawWeather`, `.jsb-c-weather.has-days`). A theme gets them in `room.weather.days` and shows them in its own weather, in its own type (`Frame.days()` in `design/screensavers/frame.js`). Themes 71 to 98 do. The first fifty keep the frame's small card with no days: he asked for the themes of the last week only. The days need `days` in the weather the page passes to `saver.update` (the bedroom: `/tvos/api/weather`; the living room: the bridge's `ambient`).
      - **One story at a time, from a long list.** "When I say more news, I want just more news in the rotation." The server sends sixteen real stories and three Onion ones (`_tvos_headlines`, `STANDBY_STORIES`), and one turns over every 20 seconds, about six minutes for the round. The living room's bridge takes all nineteen (`PHOTO_STORIES`).
      - "For you" is the bedroom's only. `homectl/suggest.py` writes it: what the agent sent on purpose first (a notice at rung 1, a reminder due soon), then a model's lines about the day, and the same facts read by plain rules when the model is down. `/tvos/api/standby` carries it as `suggestions`. `GET /tvos/api/suggestions?fresh=1` waits for the model and shows what it wrote. With the days on the screen, its line about the weather is left out (`daysShown`).
      - No blur on the panel. A panel this size over a theme that moves would be blurred again on every picture.
      - Over a theme the panel looks where the theme's own words are (`themeWords` reads the theme's page) and stands clear of them: at the right edge or the left, never the middle. A theme names the places where its picture is calm (`data-for-you="left,bottom"` on its frame.js tag), and those are tried first. That matters most for a theme that draws its words on a canvas, which cannot be read: the panel once stood on a city's news board. Where no place is clear it gives up a line at a time, down to one (`placeSide`).
      - **Look at every theme you touch, as a TV shows it:** `node tools/theme_audit.mjs OUT_DIR [id ...]` takes the pictures, with the panel over the theme and four days in the weather.
    - A living city (themes 79 to 83, `design/screensavers/city.js`) takes the remote: on the screensaver, Up looks closer at a place in the city, and from then the arrows, OK and Back are the city's (the next story, a light on or off) until Back. Before Up, OK wakes the TV as always. `themeKey` in `standby.js` hands the keys over and takes them back from a theme that says nothing for a minute; both pages now pass OK and Back to the screensaver first.
    - Any theme can do the same with `Frame.remote` and `Frame.take` in `frame.js`. Themes 84 to 87 do: Up takes hold, a small strip shows what each key does, and Down or Back gives the keys back.
    - A press in the middle of either move turns it round from where it is. Nothing starts over and nothing jumps.
    - Only transform and opacity move, each move runs once, and a screen that asks for less motion gets a plain fade.
    - A theme draws its own clock, so there the picture dissolves and the home clock stays where it is.
    - **To check it in the bedroom TV's engine on a laptop:** `tools/panel_probe` on the test page `tests/fixtures/pages/standby-home.html`, or on the real home page of a room started in the dev profile. Chrome hides the faults above, so a film made in Chrome proves nothing about the bedroom TV. With the laptop's screen locked, run it with `PROBE_SEEN=1`.
  - **The row of apps keeps its tiles** (bedroom, since 2026-10-05). The list of what was watched changes each time an app closes. The home page used to make the whole row again a few seconds after every Home press, and every logo was drawn afresh: the row flickered. Now a tile that stays is not touched.
  - **Pictures:** the bedroom loads them through the Mini's `/photo`. The living room asks the Mini for each one through its bridge (`photo`, by number), shrunk to a small JPEG, because the bridge returns at most 32 KB.
- **Remote:** one pad for two jobs. On Pointer, slide to move, tap to click, two fingers to scroll, and hold to right-click (living room). The pad has a trackpad's gain: slow for precision, further when you flick. On Arrows, swipe for arrow keys and tap for Select.
- **Below the pad:** Back and Home, then rewind 10 s, Play / pause and forward 10 s, then volume. Back presses Escape when the page has nothing to go back to. On the page an app opened on (the video it was left on, or a search), Back goes to the app's own front page: the only page behind it is the empty one the TV app holds while closed, and Back used to land there, on a blank white screen (the bedroom TV, 2026-10-04).
- **The video card** (since 2026-10-02): while a video plays, a card under the pad shows its title and a bar. Slide the bar sideways and let go to jump to that time. Under it: Skip (only while the site offers it, in the site's words, like "Skip Intro"), Captions, Next and Full screen. Both rooms run one script inside the playing page, `tvos/media.js`: the bedroom's `bridge.js` hands it to BurseStage with each media act, the P3 runs it over DevTools. Netflix seeks through its own player, because setting `currentTime` stops a Netflix film with error M7375. YouTube's Next uses its player's `nextVideo()`, because the button hides outside a playlist. On YouTube Shorts that player is hidden and its `nextVideo()` changes nothing, so the script answers with `key` and the room presses the real Down or Up key, which is how Shorts step. Full screen on YouTube works only on a video: on its menus and on Shorts the press is refused in words ("No video on this page"), because it used to pin the whole page, which then could not scroll (2026-10-04). The phone reads the video every 4 s, only while the TV tab is open and an app is up. The P3 needs `media.js` copied into `public/` beside the other shared files.
- **The field at the bottom:** opens a typing sheet. "Type on the TV" sends text to the box picked on the TV. "Ask Jarvis" takes "Open Hulu", "find Severance on Netflix" (any app with a search page), "search Hulu for the bear", or the lights: "lights off", "lamp 30%", "movie".
- **Apps:** nine app buttons, with the app now playing outlined in coral. The other services fold out below.
- **Room:** the looks, All on, All off, and each light's switch, slider and colours. A look sets every light at once; the one the room is in is lit.
- **The TV sheet:** tap the device name (P3 or Mini). In the bedroom: TV on, TV off, the input (Mini, HDMI 1, HDMI 3) and a sleep timer (off, 30, 60, 90 minutes: the app closes and the TV goes dark). Both rooms: Full screen, Screensaver, pointer speed, Reconnect; Light sync and Unpair where the room has them.

The TV is drawn at 1920×1080 and scaled to fit, so it looks the same on a 4K
panel and inside the bedroom's browser window. The arrow keys move to the
nearest thing in that direction, and the remote's pointer highlights whatever
it rests on.

## The phone remote

The remote lives in `web/remote.html`, `web/remote.css` and `web/remote.js`.
A small bar at the bottom opens four panels. Tap the open one again to close
it and see the wallpaper.

- **Volume:** one key on the dock, and a slider that opens over it (since 2026-10-04; it was a minus, a mute and a plus). Touch the key and the slider is up at once; keep the finger down and slide to change the level, or lift and slide on the slider. A slide moves the level by how far the finger travels, so a thumb that lands high never jumps the TV to full. Mute is the button under it. The slider goes away after about three seconds, or on a touch anywhere else. The iPhone app's own volume buttons move the same slider, two steps a press. How the level reaches each TV is in "The volume, as a number" below.
- **TV:** the touchpad, the scroll wheel beside it, Back, Home, back 10 s, Play/pause, forward 10 s and volume. On Pointer, slide to move, tap to click, two fingers to scroll, and hold to right-click (living room). The pointer goes further when you flick and less when you creep, like a trackpad. On Arrows, tap the ring for arrow keys (hold one to keep moving) and OK to select.
- **Scrolling in the bedroom (since 2026-10-04):** the wheel and two fingers send how far to go, 600 units for one screenful, ten times a second. The TV app adds the parts up and scrolls a little each frame with real wheel events (`BurseStage/Sources/BurseStage/BrowserPanel+Wheel.swift`), so the page glides, each site loads more as it would under a mouse, and a list of its own under the pointer (a side panel, a chat) scrolls instead of the page. It used to be a jump of a tenth of the screen or more for each message, with a read of the whole page after each; far down YouTube the screen went black, and a tap could land on the wrong video. The page is read once, half a second after it stops. A tap stops the scroll first. `WHEEL_SPEED` (most screens a second, 4) and `WHEEL_HOLD` (most screens still owed, 1.5) are in `server.py` and ride with each act, so they change with a push and no new build. The voice's "scroll down" is still one jump and a read.
- **A tap is not a slide:** the pointer waits until the finger is 8 pixels from where it landed (`SLOP` in `web/remote.js`). A finger rolls a few pixels on a tap, and each pixel used to move the pointer before the click.
- **An app with its own highlight (HBO Max):** HBO Max's website moves a white ring from tile to tile with the arrow keys, the way a TV app does, but only once something on its page is selected. So the remote opens it on Arrows, and when an arrow selects nothing the room presses Tab once to put the ring on the page. After that the arrows and OK are HBO Max's own. The arrow always goes first (after Back, HBO Max puts the ring back by itself), and a playing film gets no Tab. A page with nothing selected always gets its Tab, after a second look a moment later. It used to be one Tab for a page, kept by the page's address, and on the bedroom TV on 2026-10-04 the arrows were dead after HBO Max was closed and opened again (same address), or after an arrow pressed while it loaded. One Tab for a page now holds only while a thing that is no tile is selected (a title page's `<main>`). An app is marked with `"arrows": true` in `apps.json`. Netflix has no highlight of its own; see `design/REMOTE-NAV.md` for the plan there. The first thing Tab selects on a fresh HBO Max page is a small "Skip to Main Content" link, three presses of Down away from the first row. When the Tab lands on a link that says "Skip to", the room presses OK and Tab once more, which lands on the banner (2026-10-04).
- **A feed of short videos (TikTok, Instagram Reels):** the site's own Up and Down are the previous and the next video, so the remote opens these on Arrows too. The site's OK does nothing, so the room makes OK play or pause the video on screen. A real Enter still goes in when the page has a link, a button or a box selected (a search box, a sign-in button). The phone never swaps the pad for playback buttons there: one TikTok clip in three runs over four minutes, which used to pass for a film and flipped the phone in the middle of a scroll (2026-10-04). An app is marked with `"feed": true` in `apps.json`, and a room that can do this lists the `feed` feature.
- **X is a feed too, in the bedroom only (Chris, 2026-12-29).** X's website has no page of videos to step through, so `tvos/xfeed.js` makes one: it finds the posts with a video in the list X loaded (For you, or a search), and draws one player at a time over the whole screen, with the author and the words. Ads and GIFs are passed over. The phone's card works as on TikTok, and Comments opens the post's own page with its replies. X must be signed in on the TV: signed out, it has no list and the page stays X's own.
  - `server.py` (`_media_script`) sends it in front of `media.js` in the same file. The TV reads that file again every minute, so a change needs no restart of the TV app.
  - The app is marked `"feed_in": ["bedroom"]` in `apps.json`. In the living room X is the plain website.
  - Text on the page is hidden while the feed is up, and a browser reads hidden text as empty (`innerText`). Read text nodes instead.
  - Check a change with `tools/x_feed_real.py` (the real server and TV app on a pretend X, 20 seconds) and `tools/panel_probe/x-feed.json`.
- **Full screen on a page with no video** answers "No video on this page" and changes nothing. It used to stretch the app's frame as well. That sent the app's first address to the TV app again, which loaded it again: Full screen on an HBO Max title page went back to HBO Max's Home, and the app's three hours on screen became one minute (the bedroom TV, 2026-10-04).
- **Next on YouTube Shorts** is the real Down key. A Short opened from a link (Continue, or a link from the phone) loses its first Down; one opened with a click on its tile loses none. The room reads the clip before the key and after it, and presses once more when nothing changed (`_step_key` in `server.py`, `media()` in `livingroom/browser.mjs`). A Short changes about 0.3 s after its key.
- **Typing:** the field under the pad. "Type on the TV" sends text to the box picked on the TV. "Ask Jarvis" takes "Open Hulu", "find Severance on Netflix" (any app with a search page), "search Hulu for the bear", or the lights: "lights off", "lamp 30%", "movie".
- **Home on the phone (since 2026-10-28):** search, the scenes, Recent, then six apps (Netflix, YouTube, HBO Max, Prime Video, TikTok, Instagram: the ones he opens most). "All" shows the other 27. Under the apps: **Lights**, the room's looks as chips (one tap sets every light) and All off, then **Themes**, a row of screensaver themes (one tap uses it on this TV). Each name opens its whole screen. Home reads the room's lights once, because a read asks Govee's cloud and Govee answers ten calls a minute for a light. On a laptop the looks stay off Home while Lights is open beside it.
- **Which episode is on (since 2026-12-21).** The small player says "S1 E8" before the time, and the open player adds the episode's name. `episode` in `tvos/media.js` reads it and says where each site keeps it: Netflix and HBO Max have it as data, which the page fetches from its own site once an episode; the others write it over the video. A film shows none. Peacock was read off the real page. The other sites come from the PreMiD project's notes and have not been seen on the TV yet: the record of presses keeps `episode` with each video, so it says which apps tell it.
- **Every YouTube video goes full screen** once it plays, however it opened: the phone's list, a tap on the TV, Resume, Back or Next (`fullWhenPlaying` in `web/remote.js`). Each video goes full screen once, so one taken out of it stays out. The video already on when the phone opens is left as it is. Shorts are left alone. The phone does this, so it needs the remote open on a phone. It presses once the video has played a second: pressed at 0:00, the bedroom's video stayed small (2026-10-28). YouTube pinned the page and its player never filled it. So on YouTube, `tvos/media.js` counts only the player's own full screen, and a press that leaves the page pinned around a small player is let go and pressed again, up to three times (`ytFull`). The press waits 0.4 s after the page is let go, or YouTube does not hear it.
- **Lights:** the room's look tiles, then each light with a sideways slider and colours. Edit saves the room as it is now as a new look, or deletes one.
- **TJ:** one button feeds one portion. Below it, the meals the feeder runs by itself, which you can change. Under the meals, History lists every drop the feeder made, a day at a time, with who asked: a scheduled meal, the remote, the voice, or the feeder's own button or app. One portion is the least the feeder can drop, so there is no half portion.
- **Settings:** first the intercom and the effects, for the bedroom TV, the living room TV, or both (see "The intercom and the effects" below). Then the wallpaper, the screensaver and light sync, and the TV: power, input, a sleep timer and Hands off (bedroom), Full screen, pointer speed and Reconnect. The sleep timer closes the app and turns the TV off after 30, 60 or 90 minutes.
- **The power button** at the top right opens the TV itself: on, off, the input and the sleep timer. The bedroom's wakes the Fire TV and turns it to the Mini. The living room's was built on 2026-10-04 for an LG that is not the living room TV (it is a Fire TV; see the top of `HANDOFF.md`, and do not press Connect). As built, it works the LG over the Wi-Fi (`homectl/lgtv.py`, `POST /living-tv`): on turns it to the Jarvis PC, and the inputs are the ones the TV says it has. The first time, the sheet has one button, Connect, and the TV asks "Accept?" on its own screen. See `livingroom/README.md`, "The TV itself".

The wallpaper comes from the Mini's picture pool, the same Bing photos and
curated art both TVs show. A pick shows on that room's TV as its
screensaver, and behind the phone's glass. Each room keeps its own pick in
`var/room_wallpapers.json` (`GET /wallpapers`, `POST /wallpapers/choose`).

The bedroom TV follows the phone since 2026-10-01. After a pick,
`/tvos/api/standby` carries it (`pick`, from `wallpapers.screensaver`), and
the bedroom page (`os.js`) holds that picture up in the photo scene. With
"Change every 3 minutes" on, the photos are the collection in the phone's
order, and both take the picture at the same place in it, so they match. A
pick on the phone nudges the bedroom page at once, through the screensaver
button's own path. Before the first pick the screensaver is Smiski, and a
scene picked on the TV with left or right stays until the pick changes.

Since 2026-10-03 the phone's Settings page picks the screensaver itself, in
four tabs: Smiski (the clips by the hour, or one held: day, night, dark),
Themes (Flow, Aurora, Outside, then the fifty themes), Photos and Art. The
room's choice is `saver` in `var/room_wallpapers.json`: `smiski`,
`smiski-day`, `smiski-night`, `smiski-dark`, `flow`, `aurora`, `sky`,
`photos`, or a theme's id. A picture picked sets it to `photos`.

- **Bedroom:** `pick.scene` in `/tvos/api/standby` is the `saver`, and
  `pick.photo` is still the picture behind the home screen. `os.js` starts
  the screensaver on it, when idle and when the phone asks.
- **Living room:** the P3 cannot ask the Mini, so the phone tells it twice.
  `{type: "ambient_settings", saver}` keeps the choice in the TV page
  (`jarvis-saver` in its localStorage), and `{type: "standby", scene}` shows
  it now. The TV page starts on the kept choice when it sits idle.
- **Tile pictures:** `design/screensavers/thumbs/NN-name.jpg` (320x180, at
  `/tvos/themes/thumbs/`) and `tvos/video/smiski-*.jpg` (at `/tvos/video/`).
  A new theme or clip needs its still made by hand: see
  `design/screensavers/README.md`.

The page never asks which room it is in. The Mini fills in the room it
opens on and the bedroom's token. Each room's status lists what it can do,
and the remote hides every button the room does not have.

To try it with nothing real behind it, run `tools/remote_preview.py` (or
the `remote-preview` entry in `.claude/launch.json`) and open
`http://127.0.0.1:18147/remote`. Use `127.0.0.1`, not `localhost`: the
pretend living room checks the address the page came from.

## The app tiles wear the theme

Since 2026-11-22 the app tiles on both TVs and on the phone take the look of
the theme the room's TV shows (Chris: "redesign the apps, and the app icons
... to match the theme", then "Theme colours" for the logos).

- **Each logo has a one-colour copy** in `livingroom/public/logos/marks/`,
  white on clear. A theme paints it in its own ink. `tools/logo_marks.mjs`
  makes them; run it again after a logo is added or changed.
- **Each theme has a look** in `skins-data.js`: one of eight styles (glass,
  paper, riso, dot, pixel, soft, block, neon) and colours read from the
  theme's poster. `tools/theme_skins.mjs` makes it, and `--sheet DIR` takes a
  picture of every look over its poster. Pick a style for a new theme in
  `STYLE` there; a theme left out gets glass, or paper when its poster is
  light.
- **`skins.css` and `skins.js` are the same file on all three screens.**
  `JarvisSkins.dress` readies a tile, `JarvisSkins.wear` puts on a look. A
  TV wears the theme under its Home; the phone wears what the room's TV
  shows. The photos have no look, and keep the brand tiles.
- **The layout varies too** (Chris: "make it vary for each theme"). A
  look's `l` names the tile's shape (wide, small, square, tall, round), where
  the row sits (the whole width, or a shorter row at the left, centre or
  right, placed where the poster is calm) and whether it sits a little
  higher. `JarvisSkins.row()` gives each TV the sizes its slide needs. The
  phone changes only the tile's shape.
- **The P3 needs its own copy:** `skins.css`, `skins.js`, `skins-data.js`
  beside `tv.html` in `public/`, and the `logos/marks` folder.

## The two rooms

| | Living room | Bedroom |
|---|---|---|
| Server | `livingroom/server.mjs` on the Windows P3 | `server.py` on the Mini |
| Where apps play | Edge, full screen | The Jarvis screen's own browser, edge to edge |
| Phone remote | `jarvis.leveragedxlabs.com/living-room/`, or the room button; on the wifi, the P3's own `http://<P3>:18140/remote` with a six-digit code | `jarvis.leveragedxlabs.com` (or `/remote` on the wifi with the token) |
| Copy protection | Edge supports Widevine and PlayReady | Apple FairPlay only (Hulu was tested and plays) |
| Left side of home | The living room lights | The bedroom lights, then Continue |
| Weather | Open-Meteo, straight from the P3 | The room's own forecast (`homectl/weather.py`) |

## How the bedroom behaves

- **The launcher is the whole screen.** Since 2026-09-30 the Jarvis screen app opens `/stage`, and `/stage` is `home.html` plus `bridge.js`. The old stage (the circle, answers and drawings, `web/os.html`) is gone from the TV. `/tv` and `/os` still serve it for other uses.
- **`bridge.js` is the link to the app.** It opens and closes the app panel when the room says so, and it passes on every command for the panel. It also takes the remote's presses while no app is open (`tvos_key`, `tvos_click`, `tvos_standby`), and moves the highlight under the pointer.
- **The pointer is state, not an event** (since 2026-10-01). `stage.point()` keeps only the newest position; the app reads it off its own poll, draws a native dot above everything and sends a real mouse move into the app, so menus that light up under a mouse do. Before, each move was a 100 ms timer, an act, and a script drawn inside the streaming site, and the dot was never a mouse. Measured on the laptop: 1 to 4 ms behind the room, from 100 to 200 ms. A remote click goes straight in too (`direct`): none of the peek, quarter-second finger and gates the model needs, because a person can see the screen.
- **Continue resumes the page an app was left on.** Before an app closes or another opens, the remote notes the page the TV reports (`Recent.place`), only when it is on that app's own site and not the front door. Resume opens it. The phone only ever names an app.
- **Opening an app** fills the whole screen with no bar, corners or shadow, and keeps it for up to 3 hours. You pressed it, so the TV switches to the Mini. TV on, TV off, the input and the sleep timer go to the Fire TV over ADB (`homectl/firetv.py`); a press in the app is a person asking, which is the only thing that may move the input. The living room's go to an LG (`homectl/lgtv.py`) under the same rule, which is the wrong TV (see the top of `HANDOFF.md`), and an app opened there turns the LG to the Jarvis PC the same way.
- **Home** closes the app and shows the launcher.
- **A locked TV** never gets the whole screen. Apps open at half size. The lock is off since Megan moved out.
- **The highlight follows a class, not the browser's focus style.** WebKit only draws `:focus` while its window has the keyboard, and the bedroom's panel often doesn't. For the same reason the ring has no animation: a hidden window pauses it.
- **Tab stops on links and buttons** in the app's browser (`tabFocusesLinks` in `BrowserPanel.swift`). Without it, what Tab selects follows the Mac's "Keyboard navigation" setting, which is on on the Mini and off on a laptop.
- **A push does not reload the screen app.** The deploy hook restarts the server only, and the TV keeps the old page. After a push that touches `tvos/`, run `launchctl kickstart -k gui/$(id -u)/com.chris.burse-stage` on the Mini, while no app is open on the TV.

## The intercom and the effects

Chris asked for it on 2026-10-03: speak to either TV from the phone, the way a
HomePod intercom works, and "other fun little features" with the room lights
playing along. It is the first section of Settings on the phone remote. It
had a tab of its own for an hour; Chris the same day: "don't add it as a tab
add it in the settings tab".

- **Intercom:** hold the round button, speak, and let go. The TV plays two notes, then the voice, and shows a card with the voice as bars. Up to 30 seconds. A message shorter than 0.4 seconds, or one where the phone's microphone sent only silence, is refused, and the phone says why.
- **Voice:** Normal, Chipmunk (faster and higher), Giant (slower and lower), Robot, and Echo (the voice repeats and fades).
- **Message:** type a line and press Send. The TV plays the same two notes and shows the line large.
- **Echo:** type a word, with an emoji when you want one, and press Echo. The word scatters across the TV the way iMessage does it. In the bedroom Jarvis says it eight times at different pitches and the lights hit on each one (`homectl/echo.py`, the old `/echo`). In the living room the TV's browser says it.
- **Effects:** Confetti, Fireworks, Hearts, Balloons. Each one draws over whatever is on the TV and has its own sound.
- **Sounds:** Airhorn, Rimshot, Sad trombone, Applause, Crickets. The TV page makes each one from plain tones and noise, so no sound file is stored.
- **Bedroom, Living room, Both:** where it goes. It starts on the room the remote is on.
- **Stop** (since 2026-10-04), at the top right of the section: whatever is playing ends now. The picture leaves the screen, every sound is cut, the voice stops, and the lights go back to how they were before the effect. It goes to the TVs picked, and to any TV that got something in the last minute.

How it works, in one line each:

- **One list.** `homectl/fx.py` checks what the phone asked for, and nothing outside its list reaches a TV. The P3 checks it again (`livingroom/server.mjs`, `validateFx`).
- **One script.** Both TVs run `tvos/fx.js`. It draws on one canvas and makes its own sounds, so it also runs inside a streaming site's page.
- **The home page makes the sound.** It is always there under an open app. With an app open, the same script also runs inside the app's page to draw the picture, and it turns the app's own sound down while a message plays.
- **The voice** is recorded on the phone as plain samples (`POST /intercom`), the same as the old hold-to-talk. The bedroom's page fetches it by an id (`GET /intercom/clip`). The living room gets it inside the request, because its TV page may only load from the P3. Clips stay in memory for 5 minutes and are never written to disk.
- **The lights** play a short pattern for each effect (`homectl/fxlights.py`), on the same beat as the screen. The room is read first and put back after. A light Chris sets by hand in the middle stays his.
- **Only lights the Mini reaches directly play.** A light that is only on Govee's cloud takes a second for each change, and Govee stops answering a light that gets many changes in a minute. Today that means the three bedroom lights, the living room TV strip, and the six bulbs of the two floor lamps. A lamp bulb is slow (one change in about 0.4 seconds, over Matter), so it plays a simpler version of each pattern: `design/LAMPS.md`, "Effects on the lamps".
- **The phone is told what happened in each room.** "On both TVs", or "On the bedroom TV. Living room: the P3 is off or not answering."
- **Nothing turns the TV on or changes its input.** When the bedroom TV is off or on another input, the phone says nobody sees or hears it.
- **Stop is three things at once** (`POST /fx/stop`, `_fx_stop` in `server.py`). The TV page stops (`jarvisFx.stop()` in `tvos/fx.js`: the canvas, the sound, the voice, and an app's own sound back up). The light pattern stops and the room is put back (`fxlights.stop`). In the bedroom the echo's voice stops too (`echo.stop`). The lights do not wait for the page: a TV page that does not answer still gets its lights back. A light Chris set by hand during the effect stays his.

Not done yet:

- **TV to TV.** The intercom goes from the phone to a TV. A reply from a TV needs a microphone at that TV.
- **The iPhone app on home Wi-Fi.** A page loaded from the Mini's Wi-Fi address has no microphone (browsers allow it only over https). The website has it.
- **Telegram's `/echo`** still asks for the old stage page, which the TV no longer shows. The Echo button in Settings is the working one.

Checks: `tests/test_the_intercom_and_the_effects.py`, `tests/test_stop_ends_an_effect.py`, `livingroom/test/fx.test.mjs` (one test runs a real Chrome), and the intercom part of `tools/remote_real.py` (the real TV app).

## The volume, as a number

The slider sends `{type: "volume", level}` (0 to 100) in the same request a key press uses, so at home it rides the Wi-Fi line. A room says it takes a number with `volume_level` in its features, and its status carries the level it last knew (`volume: {level, max, age}`). `GET <room>/api/volume` asks the TV now.

- **Only the newest level goes.** The phone sends one level at a time and keeps only the newest one waiting. The room does the same toward the TV. So the TV ends where the thumb stopped and does not work through every level on the way.
- **A level never waits behind a press.** A batch of only levels skips the remote's lock in the bedroom and the press queue on the P3, so an app that is opening does not hold the volume.
- **An old number is checked first.** A level the phone learned more than 10 seconds ago may be wrong (the TV's own remote). The slider moves at once on the old number, the phone asks for the true one, and it holds its sends until the answer or 1.2 seconds. Then the slide is done again on the true number.
- **Bedroom (`homectl/firetv.py`).** The TV's volume is Android's music stream, 0 to 100. The slow way is `media volume --set N --get`: 1.03 s a call, measured twice on 2026-10-04, all of it a Java process starting on the TV. The quick way is `service call audio`, a small native program. On the real TV one change lands in 0.22 to 0.29 s, and a read costs about 0.1 s (2026-10-04, after the check passed on the Mini). It names the audio service's functions by number, and the numbers belong to one firmware, so it is off until `firetv.volume_calibrate()` has run on that firmware. That check reads three numbers and compares them with the slow way; it changes no sound. It asks for the top of the range first, because no other function answers 100, so a firmware with other numbers is found on that read. A quick set that does not take is never trusted again, and a firmware update turns the quick way off until the check runs again. If a number cannot be set at all, the key is pressed instead, 24 presses at most for one move.
- **Living room (`livingroom/volume.ps1`, `browser.mjs`).** The PowerShell that stays open for the keys also takes `get` and `set N`: Windows' own volume for the speaker in use. One line comes back for each ask. An older `volume.ps1` answers nothing; after one ask with no answer the room does not claim `volume_level`.
- **A room with keys only** (the P3 before its update): the same slide presses the volume key, once for every 14 px, and the slider shows no number.

Checks: `tests/test_the_volume_is_a_slider.py`, `livingroom/test/volume.test.mjs`, and the slider steps in `tools/remote_rpa.mjs` and `tools/remote_real.py --phone`.

## Light sync

An animation on the TV that carries on past the edge of the picture into the
Govee strip behind the TV and the light bars beside it. Start it with
**Start light sync** in the phone remote's Settings, in either room. The left and
right arrows change the effect. Without a press, it changes every 90 seconds.

- **Pulse:** rings of colour start in the middle, cross the screen, light the wall, then reach the bars.
- **Orbit:** two comets chase each other round the frame.
- **Tide:** slow, calm bands of colour drifting outward.
- **Heartbeat:** a double beat that starts in the middle and travels out.

How it works, in one line each:

- **One picture.** `lightsync.js` computes each effect as a colour at a place and a time. The screen draws it, and each strip segment gets the colour at the place where that segment sits, just outside the screen. The two cannot disagree.
- **Where the segments sit** is in `data/strips.json`. It comes from a photo of the calibration pattern: `tools/strip_calibrate.py` paints segment 0 white and the rest red to magenta.
- **The page is the clock.** It posts each frame to `/tvos/api/strip/frame` about 30 times a second. `homectl/strip.py` streams it to the strip over Govee's local "razer" command. Two seconds after the page stops posting, the strips get their old look back.
- **A strip you set yourself during a sync is yours.** It stops taking frames, and it keeps what you chose.
- **Only strips on LAN can animate.** The cloud takes a second for each change. Both TV strips have LAN Control on since 2026-10-01.
- **The living room runs the same page** from `livingroom/lightsync.mjs` on the P3, which sends the same packets. It is a helper of its own, because the P3 runs an older living room UI that is not in this repo.
- **The strips trail the screen.** The TV spends time on its picture before it shows it, and a strip shows its colour almost at once. On 2026-10-01 Chris saw the strips about half a second early. So each strip shows the picture from `lead_s` seconds ago (`data/strips.json`, -0.4 to start). To tune it by eye, open the page with `&lead=-0.5`, or post `{"lead": -0.5}` to `/tvos/api/strip/show`, then write the number that looks right into `lead_s`.
- **`/tvos/lightsync?preview`** shows the picture small, with the strips drawn round it as glows on a wall. Add `&dry` to send nothing. `&mode=pulse` holds one effect.

## YouTube search on the phone

Since 2026-10-21, words typed in the phone's search box search YouTube on the phone itself. Before, the TV opened YouTube's results page and Chris picked with one blind tap at the middle of the screen, often a Short.

- **The list comes back to the phone.** The Mini asks YouTube's own web API (`homectl/ytsearch.py`, `GET /youtube/search`). A tap opens that one video on the TV as a link (`{type: "open"}`), and it goes full screen by itself once it plays, like every YouTube video since 2026-10-28.
- **Nothing waits on a blank screen.** Suggestions come straight from YouTube to the phone. The list is asked for while he types, over the Wi-Fi line at home (`homectl/rtc.py`). The top three suggestions are fetched ahead, so a tap on one shows its list in about 20 ms. YouTube itself takes about 0.5 s for new words.
- **Shorts stay out** unless the Shorts key is on. **Recent searches** show when the empty box is tapped.
- **The other apps still search on the TV**, from the grid under the list, or from an app's own Search key on Browse.
- **Jumping inside YouTube's page instead of loading a new one was tried and dropped:** 1.3 to 1.5 s against 1.3 to 1.7 s for a full load, measured in `tools/panel_probe` on 2026-10-21.

## YouTube is the YouTube app on the phone

Since 2026-10-25 (Chris: "It should pretty much just be the YouTube app when I open the YouTube app on the phone"). With YouTube open on the TV, the phone shows a search box and, under it, the videos the TV's own YouTube page shows. A tap plays one on the TV.

- **Where the list comes from.** `tvos/media.js` reads the TV's page (verb `list`): the picks on Home, "Up next" beside a video, or a page of results. So a TV signed in to YouTube gives its own picks. Home's picks are big cards, as YouTube's own Home has them; Up next and search are small rows.
- **While a video plays**, the same search box and Up next sit under the video's buttons (the Video face scrolls), so the next video is found without leaving the video.
- **A TV signed out of YouTube has an empty Home** ("Try searching to get started", seen 2026-10-25). Then the phone asks the Mini what plays after the last video watched in that room (`GET /youtube/next`, `ytsearch.related`) and titles it "More like …". The same Mini list stands in for a page with nothing to read, such as a Short.
- **Mixes and playlists** are most of Up next beside a music video (16 of 20). They are marked Mix or Playlist and play as the list.
- **The pad** is the dock's Pointer key, as on any app.
- **Home is always there (since 2026-12-16).** Chris: "make it so I can always go back home on YouTube in the app and see recommended videos. It's too hard to find videos." With a video on, the list has two tabs, Home and Up next. It opens on Home and keeps the tab he picks. The TV's page fetches YouTube's home behind the video, as the person signed in on that TV (`picksAsk` in `tvos/media.js`), so the video plays on: 22 picks in 1.3 s on the living room TV. The picks are kept in the tab for 10 minutes and on the phone for a day, so Home is never blank while new ones load.
- **"Based on what you watched"** sits under the picks: what YouTube plays after the last six videos that room watched for 30 seconds or more, from the record of presses (`GET /youtube/picks`). It needs no sign-in. A guest gets the living room's only.
- **Show on TV** opens YouTube's home on the TV itself. It ends the video that is on.

## Live news on the phone's Home

Chris, 2026-12-04: "can we put news on here as well like local news as well as global", then "No, I mean live news." (A headline list was built first and thrown away: he wants channels, not stories.)

- **The row:** "Live news" on Home, under Themes, with Local and World tabs. A tap plays the channel live on the room's TV.
- **The channels:** `homectl/livenews.py`, `CHANNELS`. Local: ABC7, FOX 11, NBC4, CBS LA. World: BBC News, Al Jazeera, Sky News, DW, France 24, Euronews, ABC News Live, NBC News NOW, CBS News 24/7, LiveNOW, Bloomberg.
- **Why the Mini asks YouTube each time:** a live stream gets a new video id each time it starts again. The Mini reads which video `/@handle/live` lands on, kept for 10 minutes (`GET /news/live`).
- **A station not live on YouTube** opens its own live page (`site`). On 2026-12-04 NBC4 and CBS LA were such stations. KTLA has no YouTube handle that answers, and its site answered 403, so it is not on the list.
- **The owner's only.** No guest path list names `/news/live`.

## Spotify is his library on the phone

Chris, 2026-12-03: "make the spotify app on the remote actually like the mobile spotify app so i can choose songs from my phone and it is organized just like how it is on my phone by song artist album etc".

- **What the phone shows:** while Spotify is the app on the TV, the Music screen is his library: Playlists, Albums, Artists and Songs (his liked songs, by recent, title, artist or album), with Spotify's search over them. The song on the TV sits in a small player under the list. A tap on it opens the big player, and Library comes back.
- **Where the library comes from:** the Mini reads it from Spotify's Web API (`homectl/spotlib.py`, `GET /spotify/library`, `/spotify/tracks`, `/spotify/search`). It keeps the liked songs in `var/spotify_library.json` and reads them again behind an answer when the copy is older than ten minutes.
- **How a tap plays:** `POST /spotify/play` starts the pick on the TV's own Spotify page, which Spotify lists as a player: "Web Player (Safari)" in the bedroom, "Web Player (Chrome)" in the living room (`SPOTIFY_PLAYER_BEDROOM` and `SPOTIFY_PLAYER_LIVING` in `.env` change the names). A song tapped in a playlist or album plays there and the list goes on. It never falls back to another player, so a tap cannot start music on his phone or laptop.
- **The TV's page is not a player** (not signed in, or still loading after 12 seconds): the phone opens the pick's page on the TV and says so.
- **Artists are worked out:** anyone with a liked song or a saved album. The artists he follows need a permission the saved sign-in does not have. `cli.py spotify-auth` on the Mini grants it (his step: it opens a browser), and the list then includes them.
- **The owner's only:** no guest list names the `/spotify/` paths, and a guest's page keeps the song's buttons and the pad.
- **Not checked on a real TV yet (2026-12-03):** the play call. The library, the lists and search were read from his real account.

## Comments

Since 2026-10-25 (Chris: "I want to be able to scroll comments in YouTube, TikTok, whatever the heck").

- **Open and close.** TikTok and Reels: the Comments key under the pad presses the site's own button. YouTube: a Comments key among the video's buttons opens YouTube's own comments panel beside the video. From full screen it leaves full screen first, and goes back to it when the comments close.
- **Scroll.** While comments are open, a bar above the dock has Up, Down and Close, and the pad's scroll and the Up and Down arrows scroll the comments too (`send` in `web/remote.js`). Each step is most of the comment box (`comments_up`, `comments_down` in `tvos/media.js`). Before, a scroll landed where the TV's pointer sat, over the video, and on TikTok Up and Down are the next clip.
- **Checked** in the bedroom's engine (WebKit) on the real YouTube with `tools/panel_probe`: the panel opened beside the video at the TV's size, scrolled 0, 1065 and back to 532 px, and closed. TikTok's comments need a signed-in TikTok to show, so they were checked only as far as its log-in sheet.

## Every TikTok at one loudness

Since 2026-10-25 (Chris: "the audio can be higher in one TikTok and lower in another, so find a way to normalize it").

- **TikTok measures each clip itself** and sends the number with it (`volumeInfo.Loudness`; the first three clips that day were -20.2, -12.4 and -8.2, a spread of 12 dB). `tvos/media.js` sets each clip's own volume so it lands at -18: a loud clip is turned down, and a quiet one plays at full volume. A page cannot play louder than full, so a clip quieter than -18 stays a little quieter.
- **The numbers** come from TikTok's data in the page, from every answer of its API once the script runs, and for a clip still unknown, from that clip's own page, read once (about 0.7 s and 390 KB). The next clip is already in the page while one plays, so its number is usually there before it starts.
- **It starts the first time the phone reads the page** (about 2.5 s after TikTok opens) and stays on that page. The site's own volume slider no longer counts on TikTok.
- **Web Audio was tried first and dropped.** TikTok already sends its first clip through a Web Audio chain of its own, so a second one cannot attach ("Media element is already associated with an audio source node", WebKit), and the clips after it play straight from the video.
- **Not on Reels or Ultra scroll.** Reels sends no such number, and Ultra scroll's feeds run their own script (`tvos/feed.js`).

## Ultra scroll: only the video, at once, never twice

Ultra scroll puts 1 to 10 TikTok or Reels feeds side by side. Chris,
2026-10-25: "i just want to see the video only", "when i add reels or toks
it takes too long, i want to make it instant", and "when i add multiple they
all lag and start on the same one". Both TVs follow the same three rules,
read off each feed twice a second by `tvos/ultra.js`:

- **Only the video shows.** The script says where the video sits in the
  page (TikTok 88,158, 430 by 765 of the 608 by 1080 page; Reels 33,76,
  about 455 by 810). The bedroom's holder shows that box alone
  (`UltraGrid.swift`), the living room's window shows it through Chrome's
  viewport (`browser.mjs`, `ultraFit`). What the site draws on the video
  (name, caption, song, progress line) is hidden. A sheet over the page
  (comments, a sign-in) shows the whole page, so it can be read.
- **An added feed is there at once.** Three spare feeds wait loaded and
  silent: the bedroom holds their sound back with
  `setAllMediaPlaybackSuspended`, the living room minimizes them and
  refuses their `play()`. A tap on + brings one on screen in about half a
  second; it took 2 to 5 seconds before. A feed taken away waits as a spare.
- **No two feeds play the same video.** Each feed names its video
  (TikTok's player id, Reels' address). A feed on a video another feed
  showed first moves on, six times at most in a row, and not after a press
  of "previous". Fresh TikTok feeds all opened on the same video at the
  same second before.

The living room's feeds are popup windows: a normal Chrome window is never
narrower than 500 pixels, so tiles overlapped. Back over the grid closes a
feed's open comments, and with nothing open goes Home (it used to say "no
panel is open").

Checked on the real sites on 2026-10-25, signed out: `tools/ultra_qa.py`
(the bedroom's app) and `tools/ultra_living_qa.mjs` (the living room's
code, hidden Chrome). Ten feeds, ten different videos, 0 of 1156 frames
dropped in the bedroom and 2 of 1778 in the living room. A photo of the
stage every second froze three of four feeds in the test, so the Mini keeps
its photos off (`BURSE_SHOT_S=0`).

## Not built yet

- **Search pages not yet checked on a TV:** HBO Max, Disney+, Prime Video, Apple TV, Crunchyroll, Tubi, ESPN, PBS and Apple Music have `search` templates written from memory on 2026-10-01. A wrong one lands on the app's front door, nothing worse. Netflix, YouTube, Hulu, Spotify and Twitch are known good.
- **Logos for Spotify, Apple Music, Twitch and PBS** are drawn wordmarks, not the services' own artwork.
- **The P3 remote's Continue row** still opens the front door; its own page (`livingroom/public/app.js`) does not read `resume` yet. The living room server records and resumes already.

The bedroom's checks live in `homectl/tvos.py`, with tests in
`tests/test_the_tv_os_remote.py`. The phone remote's tests are in
`tests/test_one_remote_for_both_rooms.py`. The living room's are in
`livingroom/test/`.
