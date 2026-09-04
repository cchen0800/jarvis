# What went wrong tonight, from the Mini's own logs

Read 2026-09-04 01:50 from `var/conversation.jsonl`, `ears.log`,
`homectl.log`, `BurseStage/stage.log` on the Mini (22:40 to 01:40). Chris's
words are quoted as the transcriber heard them. Everything here is a
reproduction target for the night.

## 1. He points at things and Jarvis cannot find them

Fifteen click commands in twenty minutes, most of them failed. The strings:

- 00:19:12 "Now, press the gay button." -> "Which gay button? It needs a reference."
- 00:19:21 "Enter I am eighteen years old or older." -> "Got it." then "Pressed enter again."
- 00:19:29 "again. Enter and accept all cookies." -> "Which cookies are we talking about?"
- 00:19:41 "Jarvis, click on the button on this screen that says gay." -> "Dude, I still don't know which one you mean. There are probably a bunch of things that say gay on there. Pick an element, like the first one."
- 00:21:09 "Yes. Click I am 18 or older, enter." -> "it wants me to read the page again before I can click that."
- 00:21:55 "I am eighteen or older, enter on the screen." -> "Clicked it and hit enter" then "it just brought up a Google sign in page."
- 00:22:30 "Jarvis, press continue." -> "there are a couple of things that could be Continue. Which one are you looking at?"
- 00:22:57 "Now, click on the screen I am eighteen or older, enter." -> "Hit Enter." then "Pressing Enter didn't seem to do anything."
- 00:23:15 "navigate the mouse to the button on the screen that says I am eighteen or older. Click it." -> "Clicking where it should be." then "Clicked it, but nothing happened. Still on the same page."
- 00:23:43 "Can you start clicking stuff for me?" -> "Just point me at it."
- 00:25:11 "hit continue with Google." -> "Clicked it." then 00:25:24 "Looks like I clicked the Continue with Apple button by mistake."
- 00:25:36 "Apple account, sign me in." -> "Screen's not responding, I can't sign you in right now."
- 00:31:17 "last corner, click that one." -> "Clicked it. Looks like it took you to Amazon Music." (he was on Google Images)
- 01:37:25 browse stage_click like "First Impressions of GPT-6" on a YouTube search for skateboarding; `stage.log`: `panel clicked ref_3 "YouTube Premium Home"`. The first clickable thing on the page was a nav link, not a result.

Chris, 00:34:25: "He is not smart enough to know to choose stuff on the page.
I tell him to choose stuff and he doesn't."

What this needs: every clickable element carries a visible key on the screen,
Chris says the key, and the click lands on exactly that element with no model
in the loop (the Vimium idea). Spoken keys should be numbers, not letters:
the transcriber confuses B, D, E, P, but "twelve" is unambiguous. Also:
"first" must mean the first item of the page's main content, never the first
link in the header; age gates and cookie banners are usually overlays, and the
walker must see them first.

## 2. The page reader crashes on YouTube

`BurseStage/stage.log`, 01:37: `panel read failed: A JavaScript exception
occurred`, twice, right after `panel full center
https://www.youtube.com/results?search_query=skateboarding`. The walker
(`browse.SNAPSHOT_JS`) threw, so the model chose from nothing and clicked
`ref_3 "YouTube Premium Home"`. YouTube is custom elements and shadow DOM.
The walker needs to survive that (try/catch per element, shadow roots
walked, never a whole-page failure), and the failure needs to reach the log
with the exception text, not "A JavaScript exception occurred".

## 3. Claims that do not match the page

- 00:21:55 "Clicked it and hit enter" was followed by a Google sign-in page.
- 00:22:57 "Hit Enter." then "Pressing Enter didn't seem to do anything."
- 00:23:15 "Clicking where it should be." then "nothing happened".
- 00:25:11 "Clicked it." then, a turn later, it had been the wrong button.

The rule in README.md: report what happened, not what was intended. Every
click answer should come from the fresh read after the click (`landed`), and
if the page did not change, say so in the same breath, once.

## 4. A tool payload was spoken out loud

00:24:01, after "This thing sucks.", Jarvis said, literally:
`response:queue{action:resume_watching,already_watched:[2,1],confirm:false,say:Playing "React State vs Ref..." from where you left off.,what:...}My bad, dude.`
Structured text reached the speech path. Anything that looks like a payload
(braces, `key:value` runs, `response:`) must be stripped before it is spoken,
with a test.

## 5. look_up returns things he "can't read"

- 00:29:26 "Text Erin, how's it going?" -> look_up -> "I put Erins maps up, but for some reason I can't read it."
- 00:29:43 "...as an Asian man in America" -> look_up -> "I got some stats for you, but I can't read what came back."
Two look_ups in a row came back unreadable to the model. Find what the tool
returned (shape, size, encoding) and make it plain text the model can quote.

## 6. Long answers he cut off

Flags `interrupted` at 00:21:39, 00:28:40, 00:33:57 ("Diagnose it" got a
lecture on YouTube's algorithm), 00:34:50, 00:35:27. "Show it, do not read
it": a diagnosis belongs on the screen as a card with one spoken line.

## 7. Wakes that heard nothing

01:12:50, 01:13:20, 01:20:14: "wake by two snaps", session connected, "0
turns on 14s of audio; the model returned nothing", then snaps were ignored
for ten minutes. Three connects, nothing heard, while the room floor was -38
to -40 dBFS (something playing). Either the snaps were not meant for him, or
his first seconds of listening are lost. Look at what audio reaches the
session in the first two seconds after a snap wake.

## 8. Things for Chris, not for code

- Spotify on the Mini is not signed in (00:35:27, 00:41:03): "sign in on the
  browser on your MacBook Air first".
- 01:39:37 "could not mute the screen: TimeoutError" on the way to night mode.
- The Shorts-first fix (a5cf8ad, "A Short is not a video") deployed at about
  00:40, after he hit it at 00:32. Verify in the morning by asking for a video.
- Sessions close after 5 to 30 s of quiet, so he says the name a lot. Not a
  bug, but worth a look at the numbers.

## Not touched tonight, on purpose

The model refused adult sites (00:25:54, 00:27:26). That is the live model's
own policy, not this code. The slurs in the transcript are his words to his
own machine and are not a defect to fix.
