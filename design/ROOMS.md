# The living room

*Written 2026-09-18. Nothing built yet.*

Jarvis controls three lights and they are all in the bedroom. Chris wants the
living room too: two Govee lights that already exist in the account, plus a
lamp on a Kasa smart plug that Jarvis has never met.

This is not "add two more lights". It is the first time the word **room** has
to mean anything in this code.

## The thing in the way

Today every light is one flat list. `lights.inventory()` returns it,
`targets("all")` returns all of it, and a scene that says `"*"` means every
light in it. There is no room field anywhere.

So the moment the living room lights join that list, "turn off all the
lights" at bedtime turns off the living room too. Same for every scene,
`sleep`, `night`, the light show, and the big toggle on the phone. One list
means one room, and the code has quietly relied on that since the start.

Lights outside the bedroom are kept out by a hide list
([config.py:25](../homectl/config.py:25)): `Living room lamp` is named there,
so `inventory()` drops it and nothing downstream ever sees it.
[test_device_contracts.py:44](../tests/test_device_contracts.py:44) holds that
in place. The hide list was the cheap fix for exactly this problem. Now it has
to become a real answer.

## The shape

Give every light a room. Make "all" mean "all in the room he meant". Default
the room to the bedroom, because that is where he and the microphone are.

**Stage 1. Every light gets a room.**
Add a name-to-room table in `config.py` and a `room` field to each entry
`inventory()` returns. The three bedroom devices get `bedroom`, the two Govee
living room devices get `living room`. A light in no room is hidden, exactly
as the hide list hides one now, so the escape hatch survives.
`targets()` takes a room and defaults to the bedroom. Scenes resolve `"*"`
inside one room. Unhide `Living room lamp` and flip that contract test to
assert the new rule: a bedroom command never moves a living room light.

**Stage 2. The Kasa plug.**
A new `homectl/kasa.py`, shaped like the Govee `lan.py`: find the plug, turn
it on, turn it off, read it back. It joins the same inventory with
`supports: ["turn"]` and nothing else, so every caller can already see it
cannot dim or change colour. The phone sheet and the model both read
`supports` today, so neither needs to learn about plugs specifically.

**Stage 3. The phone gets a room switch.**
The Room tab grows two buttons at the top: Bedroom, Living room. `/room` and
`/set` take a room. The big toggle and the light count follow whichever is
shown. The camera cell and the light show stay on the bedroom, because the
camera and the TV are bedroom hardware.

**Stage 4. The voice.**
`set_light` gets a `room` argument and the words to reach it: "living room",
"the living room", "front room", "out there". No room said means the bedroom.
`room_state` keeps reporting the bedroom in full and adds one line for the
living room, so "are the living room lights on" is answered from the same
call he already makes every turn.

**Stage 5. Nothing else moves.**
The TV, the camera, the speaker, the ears and the stage stay bedroom-only.
The living room is lights.

## Stage 2 is done and the plug answers

Built 2026-09-19: `homectl/kasa.py`, with `tests/test_the_living_room_plug_answers.py`
holding it down. It finds the plug, reads it and switches it. Nine tests, none
of which touch the real plug.

The plug calls itself **"Living room ikea lamp"**, an EP10(US) on firmware
1.1.1, and its signal is excellent. Two surprises paid for the afternoon:

**It is not an old Kasa plug.** Old ones take a command on port 9999 with no
login at all. This one refuses that port and listens on the ordinary web port
instead, where it demands proof that you know Chris's TP-Link password before
it will say a word. So the password is not optional. It lives in `.env` as
`TPLink_User` and `TPLink_Pass`, it never goes over the wire in the clear, and
`.env` is not in git.

**The new lock still wants the old words.** Ask it the modern question every
current TP-Link device answers and it replies "module not support", which
reads like a broken plug rather than a wrong question. Inside the new envelope
it wants the old Kasa sentence, `{"system": {"get_sysinfo": {}}}`. A test
pins both halves so nobody has to learn this twice.

**Finding it takes one packet, not a scan.** The plug answers TP-Link's own
"are you there" probe with its address and its MAC. Three sweeps of 254
addresses over two days found nothing useful; the probe found it in under a
second. Never scan the subnet for this.

## Aaron's page

Built 2026-09-19, after Chris asked for a living room module his roommate
would own. Aaron reaches it through the same address Chris uses,
jarvis.leveragedxlabs.com, signed in as aaronmhung@gmail.com, and the bare
address sends him to his own page rather than refusing him.

**The gate used to answer yes or no.** That was enough while Chris was the
only person through it, because yes meant the whole app: the bedroom lights,
the television, the microphone, /finances, and /cam, which is two days of his
bedroom on tape. Putting Aaron's address on that list under the old rule
would have handed him all of it, quietly, with no line of code looking wrong.

So the gate answers **who**, and each person has a list of what they may
reach. Guests are tested before owners, because Aaron has to be on the gate's
own list to pass Caddy at all, and an owner-first test would read that as the
run of the house. The list is what a guest **may** reach, never what he may
not: a route added next month is shut to him without anyone remembering to
shut it.

**Two fences, not one.** The gate decides which routes he reaches. Then every
request of his is forced to the living room and to `strict`, which switches
off the helpful "look in the next room" fallback in `resolve()`. That
fallback is right for Chris, who says "turn off the ikea lamp" from bed, and
it is exactly the hole for a guest. So even a route that forgot its room
argument cannot take him out of the living room.

**Two leaks found by looking, not guessing.** `/room` also reported what was
on the bedroom TV, and `/presets` carried the bedroom's light names and TV
settings inside every saved look. Aaron gets `/scenes` instead, which is a
name, a label and a sentence.

**His page is a separate file.** `web/livingroom.html`, not the app. The
app's page has the control token baked into it, so serving it to him would
hand him every route the gate had just refused. His copy is served with an
empty token; his requests are authorised by the gate's own header, which
Caddy sets and a client cannot.

**One look per room.** The look a room wears was a single value for the whole
flat, so the living room page opened showing "Night" because the bedroom was
in Night. Each room wears its own now. The old `scene` key still tracks the
bedroom, because ambient and the TV restore have read it for months.

**Presets are shared, as Chris asked.** Aaron can put on all eight looks.
He cannot save, delete or reorder them, because sharing a look is not the
same as being able to delete one Chris sleeps by. That is one line in
`GUEST_PATHS` if he wants it opened.

## Aaron has the remote

Built 2026-10-06. Chris asked for Aaron to have every panel of the phone
remote for the living room, with the room picker fixed to the living room
and nothing of the bedroom.

**What he opens.** The same address, jarvis.leveragedxlabs.com. Every
address he may have saved (`/`, `/app`, `/remote`, `/livingroom`) sends him
to `/living-room/`, which is `web/remote.html` with its room fixed. The room
name at the top is a label and opens no menu. The four tabs work: the TV,
the lights, TJ's feeder and the settings.

**How the server knows him.** A third kind of guest, `living_room_remote`,
named in `HOMECTL_LIVING_REMOTE_EMAILS` (default: Aaron). `REMOTE_PATHS` in
`server.py` is the list of what that guest may call. It is still a list of
what is allowed. His page holds no token, the same as his old page.

**How the bedroom stays shut.** Three layers, each one enough by itself:

1. The bedroom TV's routes (`/tv`, `/tv/lock`, `/tvos/api/*`), the camera,
   the old app and the settings are not on his list.
2. Every request of his is forced to the living room and to `strict`, as
   before.
3. Some routes take a room another way, so `_living_only` checks each one:
   a scene by its id, a look by its name, the intercom's and an effect's
   target, and a press on the Wi-Fi line. An answer that covers both rooms
   (the scenes, the screensaver choices) has the bedroom taken out.

**Two things he does not get, because both rooms share them:** where a
picture theme's words stand (`/wallpapers/layout`), and the order of the
looks (`/presets/reorder`).

**To take the remote away again:** set `HOMECTL_LIVING_REMOTE_EMAILS=` (empty)
in `.env` on the Mini and restart. He falls back to the lights page. Do not
take him off `HOMECTL_LIVING_ROOM_EMAILS` as well: he is on the gate's own
list, so a name on no guest list reads as an owner.

**To see what he sees, with nothing real behind it:**
`.venv/bin/python tools/remote_preview.py 18152 --as aaronmhung@gmail.com`

### The one step left, and it is Chris's

Aaron's address has to go on the gate's own allow-list on the Mini, the file
`HOMECTL_SSO_EMAILS_FILE` points at. Until it does, Caddy stops him before
any of this runs. That is the line that genuinely widens who can open the
door, so it is not one to add on somebody's behalf.

## House guests get the remote and a welcome tour

Built 2026-11-20. Chris: "i have friends that are staying over and i want
to give them access to jarvis on the p3 in the living room where they are
sleeping ... Make it like a really nice apple splash screen walk through on
how to use the lights and the living room apps", then "how to use the power
and volume button, explain that their phone is the remote" and "walk
through all the different themes for the living room".

**How a friend gets in.**

1. Chris opens Settings on his remote, goes to House guests, types the
   friend's Gmail and taps Add. Share link sends them the address.
2. The friend opens jarvis.leveragedxlabs.com and signs in with Google.
3. The first time, they see the welcome tour (`web/welcome.html`): the
   phone is the remote, power, volume, the apps, the lights, every theme.
   The last button lets them through to the remote, and the tour does not
   come back. Their Settings has a Welcome tour link to see it again.
4. From then on they have Aaron's remote: every panel, fixed to the living
   room, nothing of the bedroom.

**Or a link that works on its own.** The same day Chris asked for less:
"i just want to give a link to share". He chose a link that lets a friend
add themselves. In House guests, Share makes an invite link
(`jarvis.leveragedxlabs.com/join/<code>`) and opens the phone's share
sheet. A friend opens it, types their Gmail, and is on the list; then
Google sign-in and the tour, as above. Anyone who has the link can do
that, so it runs out: three days, six people, one link at a time (a new
one ends the old one), and Stop ends it at once. Ten wrong codes in a
minute and `/join` stops answering for that minute.

`/join/*` is the second path Caddy lets past the Google gate on the Mini
(the first is `/presence/report`). The code is its only lock, and all it
can do is add a house guest: Google still checks that the person owns the
address, and the guest still gets the living room only. The page loads
nothing from behind the gate; its icon is `/join/icon.png`.

**How the server knows them.** `homectl/house_guests.py` keeps the list in
`house-guests.txt`, beside the gate's own list, and adds each address to the
gate's list too. `sso_role` reads a house guest as `living_room_remote`,
the same role as Aaron. The list follows the island friends' rules: on this
list before the gate's list, off the gate's list first, written whole or not
at all, and a list that cannot be read lets no one in as an owner.

**The tour reaches nothing.** Its pictures can be tapped (the TV turns on,
the lamps change colour, the volume moves), but they are drawings. The
Themes page reads the theme list (`/wallpapers`) and the posters, and
changes no theme. Who has seen the tour is in
`var/house_guests_welcomed.json`. Losing that file only shows the tour
again.

**To take a guest away:** Remove beside their address in House guests. It
takes them off the gate's list in the same step.

**To see what a guest sees, with nothing real behind it:** add an address
to `var/house_guests.dev.txt` in the checkout, then
`.venv/bin/python tools/remote_preview.py 18152 --as that@address` and open
`/`. The owner sees the tour at `/welcome`.

## What I need from Chris

1. **Aaron's address on the gate's allow-list on the Mini**, and a push,
   which is a deploy. Nothing here is live until both happen.
2. **What "turn off all the lights" should mean at bedtime.** My answer is
   the bedroom only, with "turn off the whole apartment" as its own separate
   phrase. Anything else means a sleepy command can leave him standing in a
   dark living room, or light one he is not in.
3. **Whether Aaron should be able to edit the shared looks.** He can put all
   eight on. Saving, deleting and reordering are closed to him, which is one
   line to change if that is wrong.

## How we know it worked

- Turn everything off from the bedroom. The living room lights do not move.
- Say "turn on the living room lights". Both come on, the bedroom does not.
- Every saved look still touches three lights, not five.
- The plug answers on and off, and the phone shows no brightness slider on it.
- The whole test suite still passes, and the contract test now guards the new
  rule instead of the hide list.

## Worth knowing before you start

Both living room Govee lights are **cloud only**. They have no address on the
network, so every command spends one of the 10,000 daily Govee calls and takes
about a second, where the bedroom lights are instant and free. Turning on LAN
control for them in the Govee app moves them onto the fast path and is worth
doing first. Until then, do not put them in a light show: a show is hundreds
of calls a minute.
