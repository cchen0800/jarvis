# The bar: when Smiski Island is ready to play

This file says what "ready" means, with numbers. The gate
(`gameloop/gate.sh`) runs a check for each part after every session. No
session may change this file. If a number here looks wrong, a session writes
why under "For Chris" in the journal and keeps to the number.

The plan is `design/GAME.md`. This file adds nothing to the game. It only
says how to prove the game works.

## 1. The rules (`tools/island_sim.py --gate`, the test player)

The test player is a script that plays the game with no phone and no TV.
It plays 1,000 made-up players, each with a seed of its own, for 180 days
of play.

The players come in three kinds, in equal parts:

- **Daily:** comes every day.
- **Weekdays:** skips every Saturday and Sunday.
- **Forgetful:** comes every day, and once a month stays away 7 days in a row.

Each kind is split in three by how it picks a pep talk: the tone that fits,
one tone always, or at random.

The check passes when all of this is true:

- **Nobody is stuck.** Every player reaches day 180 of the story on the
  180th day they play. No error, and the saved island is valid after every
  step.
- **The same seed gives the same game.** Two runs give the same result, byte
  for byte.
- **Confidence grows at the story's pace.** At the end of months 1 to 6 a
  Daily player who picks the fitting tone stands on step 2, 4, 5, 7, 8, 10
  (one step more or less is fine before month 6). Every player stands on
  step 10 after the feast on day 180. No player reaches step 10 before
  day 150.
- **A moment is a real question.** For a player who picks at random, over
  the whole game: Great is 35 to 55 in 100, OK is 25 to 45, Oops is 10 to 25.
- **The pep talk matters.** A player who picks the fitting tone gets Great
  at least 10 in 100 more often than one who picks at random.
- **It is not a grind.** No player gets three Oops in a row more than twice
  in one game. The big moment of a week (Friday) never fails three weeks in
  a row.
- **Needs look after themselves.** For a Daily player no need sits at zero
  for more than 2 days in a row.
- **A missed day costs what the plan says.** After 1 day away it waits at
  the pier. After 3 it hides, and needs one day of care. After 7 it is away
  on the ferry, and it is back the day the player returns. Trust is never
  below zero. No Smiski is ever lost, and the story goes on within 2 days of
  play after any time away.
- **Shells make sense.** A Daily player rolls for a thing one to four times
  a day, not five and not none. Shells never go under zero. After 180 days
  that player has found most of the things, and not every one.
- **It is fast.** 1,000 players for 180 days in under 60 seconds.

The check runs on the weeks of the story that exist, and on the plan of each
week (who, where, how hard, which tone fits) for the weeks whose words are
not written yet.

## 2. The story (`tools/island_story_check.py`)

For every day of every week that is written:

- **The day is whole.** A card of news for the morning. One moment, with
  who it is with and where. Three pep talks to pick from, each in a tone of
  its own. A line for each way it can turn out (Great, OK, Oops). In the
  evening, what your Smiski says for each way, and three answers.
- **The week has its shape.** Monday a wish, three small moments, Friday the
  big moment, a town event at the weekend. The week's name is the one in
  `design/GAME.md`.
- **Names and places are real.** Every name is in the cast. Every place is a
  spot on the island (`design/village/plan.js`). Nobody shows up before the
  week they arrive. No place is used before it opens.
- **The words match the rules.** Who, where and the fitting tone are the
  same in the words and in the week's plan.
- **Lines are short.** News: 90 letters at most. A pep talk: 60. Any other
  line: 120. No line has more than two sentences.
- **Words are plain.** No em dash. No word from the list of hard words the
  checker holds. A sentence has 14 words at most.
- **Nothing repeats.** No line shows up twice in the whole story. No day
  starts with the same words as the day before.
- **A line never names a thing the game does not have:** no real money, no
  real person, no brand but Smiski.

A session that reviews the story also reads it as a player. It should be
light, cute and funny, never mean, never sad for more than one day.

## 3. The phone (`node tools/island_rpa.mjs --gate`)

The tool starts its own pretend server on a free port, taps the phone page
(`/island`) in a browser with no window, and stops the server.

- **One whole day by taps:** the news, the pep talk, a snack, a pat, the
  evening, sleep. Then the night runs and the next day starts.
- **Four widths:** 320, 375, 430 and 768 wide. Light and dark.
- **Nothing is wider than the screen**, and nothing hides under another thing.
- **Every button is at least 44 by 44.**
- **No error** in the page's console, and no request fails.
- **A reload keeps the place.** In the middle of a day, the page comes back
  to the same step.
- **A second tap does nothing twice.** Two fast taps on one button act once.
- **Each person has their own Smiski.** A second person sees their own, and
  cannot act for the first.
- **The first screen shows in under 1 second** on this machine.
- **The Closet.** It shows every thing. A roll shows what came out on a card
  that fits the screen. Wear puts the thing on, and a tap takes it off.
- **The words on the page** are one word or a short noun on every button
  and tab. No line tells the player what they can see already.
- **A picture of every screen** goes to `var/island-shots/`, so a session
  can look at each one.

## 4. The TV (theme 78)

- **The island's own checks pass:** `node design/village/map_check.mjs` and
  `node design/village/life_check.mjs 600`.
- **The page in git is the page a fresh build gives**
  (`python3 design/village/build_theme.py`).
- **One frame costs 8 thousandths of a second at most** on the laptop at
  3840 by 2160 (`design/village/bench.sh 200 2`). It costs 3.5 today. A TV is
  slower than the laptop, so this number may not creep up.
- **The page asks for nothing by itself.** It draws what it is told in a
  message, as it takes `{orbit: ...}` today. With no message it is the
  screensaver it is today.
- **Each scene has a picture** that a session looked at: a name over a
  Smiski, a walk, a meeting, the close camera with its line, the pier, the
  ferry, a feast.
- **A name can be read from the couch:** at 3840 by 2160 the letters of a
  name are at least 28 dots high when the close camera is on it.

## 5. The whole repo

- **The unit tests:** no test fails that passed when the loop started, and
  the number of tests never goes down.
- **Every rule of the game has a test** that fails when the rule is broken.
- **One place for each fact.** The rules live in `homectl/island.py`. The
  phone page and the TV page draw what the rules say and decide nothing.

## 6. Never

- No real money, and no way to pay.
- No push, no deploy, no TV, no Mini, no P3. Chris does those, each on a yes.
- Nothing a player types leaves the island's own saved file.

## Ready

The game is ready to play when every item in the list of work is done or set
aside with a reason, every check above passes, and two audits in a row find
nothing that is broken or confusing.
