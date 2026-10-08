# The journal of the story lane

Every session of the story lane adds one block at the end. The main lane's
journal is `JOURNAL.md`, and the blocks for weeks 1 and 2 are there.

## For Chris

Questions only Chris can answer, one line each, with the answer the story
was built to. Chris's words win over the bible (`design/village/story/BIBLE.md`).

- 2026-10-07. The names. Mochi, Captain Nori, Rail, Wasabi, Old Yuzu, Kabu, Luna and Tofu stay. For the twins, the guards and the mayor Chris said "make the names kinda like zelda names", then picked: the twins are Nav Nav and McGov (his own names, were Pico and Poco), the guards are Sir Gorran and Sir Tibb (were Sir Lin and Sir Ko), the mayor is Mayor Dorbo (was Dango).
- 2026-10-07. The cat. Chris: "island cat is gonna be TJ like my actual cat (i want him to be a big cat in the distance and also like a turtle spirit kinda in avatar". Asked how, he chose "Small cat and giant spirit": TJ is the everyday cat up close, and on big nights a giant TJ shows far off, old and calm. Your Smiski slowly works out they are the same cat. TJ is "he".
- 2026-10-07. Love Island. Chris: "can we incorporate themes of love island here", "or references to love island". He chose "Winks all through": one nod every few days, turned cute, and the plot stays. The crush on Luna stays small and is never said.
- 2026-10-07. How the work goes. The story hand keeps writing while Chris reads the digest, and hands each week that passes its checks to the builders itself.
- 2026-10-07. The bible. Asked whether to update it, Chris said: "yes update it". `BIBLE.md` now has the new names, TJ in two sizes, and the Love Island rule.
- 2026-10-07. What comes next. Chris picked "Draw the giant TJ" first. FS002 was already the next open item.
- 2026-10-07. How TJ looks. Chris sent four photos of his cat and said "this is what tj looks like, make him look like this". TJ is white and fluffy, with a black cap on his head, one black patch on his back, a bushy black tail and a calm stare. The photos are in `design/village/story/tj/` (made smaller, with no data from the phone). FS003 asks the builders to draw the small TJ that way; FS002 gives the far hill the same marks.


## STORY T016, 2026-10-07 06:58
Outcome: Week 3 has its words. Your Smiski follows the smell of bread to the market, hides behind the jam stall, runs from two saluting guards, finds a roll on its doormat, and on Friday says its first hi to Mochi. At the weekend Mochi names a roll after it.
Proof:
- `tools/island_story_check.py`: "weeks 1, 2, 3 pass (21 days)", on the first draft.
- `tools/island_sim.py --gate`: all clear, 1000 players in 35 s.
- Whole suite: 2809 ran, 2 failed. `test_a_stream_that_throws_stops_asking` is the known one. `test_the_script_and_style_are_served` fails alone too, on a .woff2 font file served to the remote; this week touched only a story file, so it came in with the base, not with this week.
- Read every line again out of order. Cut two Neko-takes-the-bread jokes to one (day 18), and rewrote two clumsy lines (day 20 Oops evening, day 21 comfort).
Files: design/village/story/week03.json
Commit: 1a1960e, and this one (the mark and the journal)
For the next session:
- One line I am proud of: "Two guards saluted me, and I saluted back. Am I a guard now?" (day 17, Great).
- Week 9 must pay off the roll with its name (day 20): the flat roll Mochi bakes is the one called {name}.
- Day 19 news: Mochi baked a loaf shaped like a box. A later week can bring it back.
- Week 4 opens at step 2 with Mochi on the beach. Your Smiski knows Mochi by name now, and has said one hi. It does not know Rail or Dango yet.
- The guards have saluted it once (day 17). From here they salute every time.
- The main lane's `test_the_script_and_style_are_served` fault is theirs to look at, not this lane's.

## STORY T017, 2026-10-07 07:05
Outcome: Week 4 has its words. Your Smiski picks a picnic spot, carries a basket for Mochi, is the whole crowd for Dango's practice speech, sits near the twins at the pond, eats one whole sandwich on the blanket, stays through Dango's long speech, and at the feast a gull steals its sandwich while Rail laughs.
Proof:
- `tools/island_story_check.py`: "weeks 1, 2, 3, 4 pass (28 days)". The first draft had 6 faults (lines with 3 sentences, one with 15 words); all rewritten.
- `tools/island_sim.py --gate`: all clear, 1000 players in 18.9 s.
- Whole suite: 2809 ran, 2 failed, the same two as last session (`test_a_stream_that_throws_stops_asking`, `test_the_script_and_style_are_served`). This week touched only a story file.
- Read every line again out of order. Rewrote two pep talks that needed a second read (day 23 brave, day 24 brave).
Files: design/village/story/week04.json
Commit: e11a514, and this one (the mark and the journal)
For the next session:
- One line I am proud of: "I sneezed in his speech, and he thought it was clapping. I let him." (day 24, Oops).
- The picnic runs both weekend days: Saturday is Dango's speech (day 27), Sunday is the food and the gull (day 28, the feast).
- Week 5 must pay off Rail's laugh: on day 28 Rail laughed at the gull taking its sandwich, and in the Great turn she shared half of hers (with pickles). Rail met it at the picnic, so week 5 can have it know her name.
- Rail sat alone at the edge of the picnic (day 28 kind pep). That fits her want: someone to skate with who does not show off.
- Your Smiski has now met the twins at the pond (day 25, a leaf boat from Pico).
- Dango said "brief" seven times (day 24). His speeches can keep that count going.

## WRAP none, 2026-10-07 06:52
Outcome: Chris has a report of the story lane's run: weeks 3 and 4 written, 28 of 180 days have words, nothing on a screen yet.
Proof: read both STORY blocks above, the list's marks and `git log 0512c60..HEAD`. No code changed, so no suite run.
Files: design/village/game/reports/2026-10-07-0629-story.md
Commit: this one
For the next session: week 5 (T038) must pay off Rail's laugh and her half sandwich from day 28, and your Smiski now knows her name.

## STORY T038, 2026-10-07 06:59
Outcome: Week 5 has its words. Your Smiski goes to the skate spot, watches Rail from the edge, trips on the twins' lucky pebble and laughs with her this time, gets a helmet off the ferry from Nori, rolls down the small ramp, helps Rail set up, and cheers when she falls at her show and lands it on the second go.
Proof:
- `tools/island_story_check.py`: "weeks 1, 2, 3, 4, 5 pass (35 days)". The first draft had 21 faults (lines with 3 sentences, sentences over 14 words, and "Show" in a banner read as a name); all rewritten.
- `tools/island_sim.py --gate`: all clear, 1000 players in 53.7 s.
- Whole suite: 2809 ran, 3 failed. Two are the known ones (`test_a_stream_that_throws_stops_asking`, `test_the_script_and_style_are_served`). The third (`test_a_wake_in_the_middle_of_coming_up_turns_round_on_the_spot`) passed alone right after (14 tests OK); the run was slow (271 s), so it is a timing flake. This week touched only a story file.
- Read every line again out of order. Rewrote three: day 32 news (the box "had your house on it"), day 31 laugh answer (needed a second read), day 34 moment.
Files: design/village/story/week05.json
Commit: d8532e1, and this one (the mark and the journal)
For the next session:
- One line I am proud of: "I rolled down the ramp! Rail said nice helmet, and then said it was on backwards." (day 33, Great).
- Your Smiski knows Rail by name, and they laugh together now (day 31). She says "whatever" and then helps.
- The helmet came on the ferry (day 32). Nobody says who sent it. A later week can answer that, or leave it.
- Day 32 sets up the boxes on the ferry. Week 17 brings Tofu's box the same way.
- Week 6 opens on the pier with Nori. Your Smiski has met Nori at the quay twice (week 1, day 32), so it can talk to him plainly now.
- Week 20 must pay off Rail's lessons: lean forward, bend the knees (days 30 and 33).

## STORY T039, 2026-10-07 07:05
Outcome: Week 6 has its words. Your Smiski asks Nori if it can fish with him, walks to the last plank of the pier, hears the fish tale grow from a boat to the hall, catches a boot that Neko moves into, and lets its first tiny fish go home. At the contest Nori's tale wins the prize for the biggest fish, and he yawns twice.
Proof:
- `tools/island_story_check.py`: "weeks 1, 2, 3, 4, 5, 6 pass (42 days)". The first draft had 9 faults (3-sentence lines, sentences over 14 words); all rewritten.
- `tools/island_sim.py --gate`: all clear, 1000 players in 24.5 s.
- Whole suite: 2809 ran, 3 failed, the same three as for week 5. `test_a_wake_in_the_middle_of_coming_up_turns_round_on_the_spot` fails in the full run twice now, and passes alone (14 tests OK). It reads no story file, so it is timing under load, not this lane's words. The main lane may want to look at it.
- Read every line again out of order. No rewrite needed after the check's fixes.
Files: design/village/story/week06.json
Commit: fecfbc9, and this one (the mark and the journal)
For the next session:
- One line I am proud of: "Somewhere a fish is walking around with one boot." (day 39, laugh).
- Nori yawns twice on day 42. Week 21 pays that off ("yawns twice" at the lighthouse).
- Nori's fish so far: a boat, then the hall (day 38), then bigger than the quay (day 41). Keep it growing.
- Neko has a boot house now (day 39 Great). Neko still never sits on its head before week 24.
- Week 7 opens at Kabu's field. Your Smiski has not met Kabu yet. It is at step 3 going to 4: whole sentences, told in order.

## STORY T040, 2026-10-07 07:11
Outcome: Week 7 has its words. Your Smiski asks Kabu for a row, digs it and meets a worm, plants a seed and whispers it a secret name, waits in the rain with Kabu, finds its first sprout, helps the windmill turn again, and cheers when Kabu's turnip wins Dango's ribbon.
Proof:
- `tools/island_story_check.py`: "weeks 1, 2, 3, 4, 5, 6, 7 pass (49 days)". The first draft had 30 faults. Most were the names "Pebble" and "Drizzle": the check takes any capital word that is not in the cast as a fault. That is the open item F002, which says to write around it until it lands, so I did. The rest were long lines.
- `tools/island_sim.py --gate`: all clear.
- Whole suite: 2809 ran, 3 failed, the same three as weeks 5 and 6 (the clock one again passes alone and reads no story).
- Read every line again out of order.
Files: design/village/story/week07.json
Commit: 201c897, and this one (the mark and the journal)
For the next session:
- One line I am proud of: "I put my seed in and gave it a name. I will not say it, in case it gets shy." (day 45, Great).
- The seed's name is a secret for now, and the prize turnip is "Kabu's turnip". When F002 lands, a STORY session can name them Pebble and Drizzle, as the bible has it (days 45 to 49). Week 8 and later can then say the name, or reveal it as a small joke.
- Kabu left a pile of new planks at the windmill (day 48 news, and the teach answer says to keep them dry). Week 20 builds the boat from them.
- The windmill squeaks like Wasabi's door (day 48 Great). Week 10 can pick that up.
- Week 8 is the month 2 feast, market day, with Mochi, the twins and Rail. Your Smiski has a thing now: the sprout, the board, the fish.

## STORY T041, 2026-10-07 07:21
Outcome: Week 8 has its words. Your Smiski picks a cup of sprouts from its row to show, says hello to people at Mochi's stall, paints a sign with Pico, paints a new one with Poco after the twins knock it into a puddle, runs its own stall for a morning and talks to a visitor in a big hat, shows Rail its stall, and sells its sprouts for shells on market day.
Proof:
- `tools/island_story_check.py`: "weeks 1, 2, 3, 4, 5, 6, 7, 8 pass (56 days)". The first draft had 5 faults, all lines with 3 sentences; all rewritten.
- `tools/island_sim.py --gate`: all clear, 1000 players in 20.5 s.
- Whole suite: 2809 ran, 2 failed (`test_a_stream_that_throws_stops_asking` and `test_the_script_and_style_are_served`), both in the set that failed before. The clock test passed this time.
- Read every line again out of order. Changed "the fish" to "the helmet" on day 50, because it let the fish go in week 6.
Files: design/village/story/week08.json
Commit: a1917c4, and this one (the mark and the journal)
For the next session:
- One line I am proud of: "I sat on my wet sign, so now I am the sign. Pico says I should stand at the front." (day 52, oops).
- Mochi baked a new roll under a cloth and keeps it a secret (day 56 news and great evening). Week 9 opens on it: the new roll is the flat one, and it has your Smiski's name.
- Your Smiski's thing at the market is sprouts from its row. It has shells now (days 54 to 56). Day 56 teach says Kabu sells good seeds.
- The twins painted the playground slide blue (day 52 news), and the oops paths left your Smiski with blue feet (days 52, 53).
- Rail fell into the sprouts on day 55 oops, her running joke. Week 9 is Mochi and Neko only.

## STORY T042, 2026-10-07 07:28
Outcome: Week 9 has its words. Your Smiski bakes with Mochi at dawn, says her new roll looks a bit flat, sees her go quiet and stop waving, asks Neko, then asks Mochi and learns the roll had its name. At film night Mochi sits at the other end, and your Smiski saves her a seat. Neko leaves a crust on its doormat, and it thinks it knows the word.
Proof:
- `tools/island_story_check.py`: "weeks 1 to 9 pass (63 days)". The first draft had 5 faults (long sentences, one 3-sentence line); all rewritten.
- `tools/island_sim.py --gate`: all clear (1000 players in 39.7 s; the main lane may have run its checks at the same time).
- Whole suite: 2809 ran, 3 failed, the same three as weeks 5 to 7.
- Read every line again out of order.
Files: design/village/story/week09.json
Commit: 6b3f032, and this one (the mark and the journal)
For the next session:
- One line I am proud of: "Mochi laughed at the same part I did. We were far apart, but it was the same part." (day 62, ok).
- Nobody says "sorry" in week 9. Week 11 owns the word. Day 63 ends with "I think there is a word for this" and the teach answer "The word is short. You know it already."
- Mochi is quiet, never cross, and never sad in a line. Week 10 is Wasabi; Mochi only comes back in week 11.
- Mochi wrote your Smiski's name on a little card by the flat roll (day 61). Week 11's loaf named Sorry can sit by the same card.

## STORY T043, 2026-10-07 07:34
Outcome: Week 10 has its words. Your Smiski knocks on Wasabi's door, hears his notebook of complaints, finds him counting waves on the back beach, brings him a roll, and asks him out. He sits at the very edge of the square on lamp night, then complains about Mochi's oven bell, and your Smiski finds they are both a bit right.
Proof:
- `tools/island_story_check.py`: "weeks 1 to 10 pass (70 days)". The first draft had 3 faults (a long news line, two 3-sentence lines); all rewritten.
- `tools/island_sim.py --gate`: all clear.
- Whole suite: 2809 ran, 2 failed, both in the known set.
- Read every line again out of order. Two lines said "reads it" and needed a second read; they now say "reads {name}".
Files: design/village/story/week10.json
Commit: c5aee35, and this one (the mark and the journal)
For the next session:
- One line I am proud of: "I saved Wasabi a seat in the middle. He carried it to the edge, with me on it." (day 69, oops).
- Week 7 said the windmill squeaks like Wasabi's door, and the bible says Wasabi wrote about your Smiski's door (page four). Week 10 keeps page four on your Smiski's door (day 65). Both doors can squeak.
- Wasabi and Mochi disagree only about the oven bell (day 70). Week 12 makes them up at the pond.
- Your Smiski is in Wasabi's notebook now, page twelve (day 66 laugh answer).
- Week 11 opens with "sorry". Mochi is still quiet with your Smiski, but she looked out at the bell on day 70 oops.

## STORY T044, 2026-10-07 07:41
Outcome: Week 11 has its words. Your Smiski practises sorry on you, on Neko, and on Sir Lin (for running from the salute in week 3), steps on Neko's tail and says it for real, then says sorry to Mochi at her stall. Mochi names her best loaf yet "Sorry", and Sir Ko wants a slice.
Proof:
- `tools/island_story_check.py`: "weeks 1 to 11 pass (77 days)". The first draft had 5 faults. Two were "Practise" and "Louder" at the start of a sentence: the word list lacks the British spelling and the -er form, so the check reads them as names. Write around them.
- `tools/island_sim.py --gate`: all clear.
- Whole suite: 2809 ran, 3 failed, the same three known ones.
- Read every line again out of order.
Files: design/village/story/week11.json
Commit: 6b43e39, and this one (the mark and the journal)
For the next session:
- One line I am proud of: "I bowed and bumped Neko's nose. So I had two sorries to say, and I said both." (day 72, oops).
- The loaf's name is written as a quote, "Sorry.", so the check reads it as a word, not a name.
- Mochi and your Smiski are friends again from day 75. Week 12 needs Mochi and Wasabi to make up at the pond, over the oven bell (week 10, day 70).
- The guards now know your Smiski ran from them once (day 73). Sir Ko likes Mochi's loaf (day 77).

## STORY T045, 2026-10-07 08:05
Outcome: Week 12 has its words. Your Smiski learns from Kabu what a lantern needs, gets a seed bag with a sun on it, gets string and grumbled knots from Wasabi, and meets Luna at the pond, who says to aim for the star called Toast. It brings Mochi and Wasabi to the pond, where the oven bell turns out to mean warm bread. Wasabi makes a square lantern, and on lantern night both lanterns float out.
Proof:
- `tools/island_story_check.py`: "weeks 1 to 12 pass (84 days)". The first draft had 26 faults, almost all lines of 3 sentences; the limit is 2 per line, 14 words per sentence, 60 letters for a pep talk, 90 for the news.
- `tools/island_sim.py --gate`: all clear, 1000 players in 7.1 s.
- Whole suite: 2831 ran, 3 failed, the same three known ones.
- Read every line again out of order. A star named "Cushion" was cut: the check reads it as a name not in the cast.
Files: design/village/story/week12.json
Commit: 3e4d255, and this one (the mark and the journal)
For the next session:
- One line I am proud of: "Mochi rings the bell when the bread is warm. Wasabi likes warm bread, so now he likes the bell." (day 82, great).
- Week 13 pays off the pond: the day 84 news says the water sat a little low on the stones. Week 13 opens there.
- Luna is met on day 81. She knows your Smiski now. Toast and Second Toast are named (things.json says week 12). Week 19 pays off the star for the lantern.
- Wasabi wrote "Fine." in his notebook about the bell (day 83), and said "Fine." on lantern night. It is his word for happy.
- Wasabi made a second lantern "for nobody" (day 83 ok). It was for Mochi; a later week can say so.

## STORY T046, 2026-10-07 08:20
Outcome: Week 13 has its words. The pond runs low after lantern night, the fountain coughs and stops, your Smiski carries water to Kabu's turnips, and finds the guards keeping the last puddle safe. At the town meeting it stands up and says someone must go up the mountain. Dango's speech runs nine pages, and on Sunday Sir Ko points at the mountain, then at your Smiski.
Proof:
- `tools/island_story_check.py`: "weeks 1 to 13 pass (91 days)". The first draft had 6 faults. Words in quotes count as sentences ("You came back. Good." made 3). "score" is a hard word. A pep talk repeated week 4's "Count how many times he says brief".
- `tools/island_sim.py --gate`: all clear, 1000 players in 4.1 s.
- Whole suite: 2831 ran, 3 failed, the same three known ones.
- Read every line again out of order. One turn mixed tenses ("calls it a test, and {name} passed"); it now says "and says {name} passed".
Files: design/village/story/week13.json
Commit: 07d9930, and this one (the mark and the journal)
For the next session:
- One line I am proud of: "The chair went first. You went second." (day 89, laugh answer).
- Kabu named a turnip "Dust" (day 85 ok). Drizzle is still his favourite and is thirsty.
- Sir Ko pointed at your Smiski on day 91 great: the island now half expects it to go up. Week 14 starts with one flight of stairs.
- Your teach answer on day 91 says "The mountain starts with the stairs." Week 14 can open on that.
- The fountain is dry from day 86 until week 16, where it splashes the guards.

## STORY T053, 2026-10-07 08:02
Outcome: Week 14 has its words. Your Smiski climbs one flight of the mountain stairs with Neko, looks down from the top past a gull, does two flights behind Neko's tail, and waves at someone high up who waves back (Kabu says it is Old Yuzu). On Friday it sees the whole town from the top of the first stairs. At the weekend the town passes forty buckets to Kabu's field, and your Smiski starts a bucket song.
Proof:
- `tools/island_story_check.py`: "weeks 1 to 14 pass (98 days)". The first draft had 6 faults: two news lines over 14 words, one evening of 3 sentences, "trust" as a hard word, and two short lines ("Tougher than Sir Lin.", "Feet first") that the check reads as names because a capital word starts a sentence with no verb before it.
- `tools/island_sim.py --gate`: all clear, 1000 players in 5.8 s.
- Whole suite: 2854 ran, 2 failed, both known (the wake stream test and the remote's served script).
- Read every line again out of order. "the small one far above" became "someone far above".
Files: design/village/story/week14.json
Commit: 3d03c4e, and this one (the mark and the journal)
For the next session:
- One line I am proud of: "Your house is a dot. You live in a dot." (day 96, laugh answer).
- Your Smiski has not met Old Yuzu yet. It saw a light, steam and a wave from her hut (day 95). Week 15 is the first time they speak, so her first words can be "Tea. Hot. Wait."
- The teach answer on day 96 says "Look up from there. The hut is next." Week 15 can open on that.
- Drizzle stood up straight after the buckets (day 98 news), but there is still no rain. Week 15's weekend (the rain dance) keeps it dry.
- A gull owns the first flight of stairs (day 93). A later climb can meet it again.

## STORY T054, 2026-10-07 08:10
Outcome: Week 15 has its words. Your Smiski climbs to the hut and meets Old Yuzu, who says "Come in." It waits out her hot tea, follows the dry stream up toward the lake, and hears a slow drip with its ear on a stone. On Friday it finds the one big rock that blocks the lake. At the weekend the twins' rain dance brings no rain, and it cheers Poco up.
Proof:
- `tools/island_story_check.py`: "weeks 1 to 15 pass (105 days)", on the first draft.
- `tools/island_sim.py --gate`: all clear, 1000 players in 4.2 s.
- Whole suite: 2854 ran, 3 failed: the two known ones, and the slow clock test in test_the_remote_keeps_a_record, which passes alone (40 tests OK). It is a timing flake in a full run and has nothing to do with story files.
- Read every line again out of order. Day 105's wish and teach answer were rewritten: the teach answer named the twins for next week, but week 16 has Rail and Wasabi, not the twins.
Files: design/village/story/week15.json
Commit: d94ceb1, and this one (the mark and the journal; it also fixes the time on the T053 block)
For the next session:
- One line I am proud of: "I sat on a rock to rest, and it was the rock. I found it by sitting on it." (day 103, oops).
- Yuzu speaks one or two words per quote, because each quoted word with a full stop counts as a sentence. "Tea. Hot. Wait." whole breaks the 2-sentence limit.
- Yuzu said "Twins." about a sock in the dry stream (day 101). The twins never owned up. A later week can have them say "It was a bit us."
- The rock sits where the stream leaves the lake. Week 16's big moment pushes it with Yuzu.
- Still no rain at the end of week 15. The fountain stays dry until week 16's water feast.

## STORY T055, 2026-10-07 08:15
Outcome: Week 16 has its words. Your Smiski climbs the whole mountain with a small walking stick, leads Rail up three flights, and gets Wasabi to a view he calls fine. At the lake it finds a flat spot on the rock, and on Friday it pushes the rock over with Old Yuzu, the water runs, and its flag goes on the top. At the water feast the fountain splashes the guards.
Proof:
- `tools/island_story_check.py`: "weeks 1 to 16 pass (112 days)". The first draft had 2 faults: Rail's line with "Whatever." in quotes made 3 sentences, and one news line was 93 letters.
- `tools/island_sim.py --gate`: all clear, 1000 players in 3.4 s.
- Whole suite: 2854 ran, 3 failed: the two known ones, and a clock test in test_the_big_clock_grows_out_of_the_small_one that passes alone. It reads no story file. It is a timing flake in a full run, like the slow clock test in week 15's run.
- Read every line again out of order. Rail's oops evening now makes sense: she falls when watched, so it offers to look away.
Files: design/village/story/week16.json
Commit: 57baebe, and this one (the mark and the journal)
For the next session:
- One line I am proud of: "Your legs must be noodles. Happy noodles." (day 110, laugh answer; the bible's step 7 line).
- The flag is on the top from day 110. The pond is full again from day 111, and the fountain works.
- Wasabi's notebook page two says your Smiski is brave (day 108 oops). He went red. A later week can bring it back.
- A small walking stick appeared at the stairs on day 106. Nobody said who left it. It was Yuzu; week 25, when she comes down, can say so.
- Mochi named every loaf of the water feast after a raindrop (day 112).
- Week 17 is Tofu's box. The bible says it pays off week 1 nearly line for line, so read week01.json first.

## STORY T056, 2026-10-07 08:20
Outcome: Week 17 has its words. A box that squeaks comes in on the ferry, and Tofu says sorry from inside it. Your Smiski sits by the box, brings its own old box, and on Friday talks to Tofu the way you talked to it, until one eye peeks out. After Nori's bonfire, Tofu waves back, and Neko sits on Tofu's lid.
Proof:
- `tools/island_story_check.py`: "weeks 1 to 17 pass (119 days)". The first draft had 5 faults: two sentences over 14 words, two lines of 3 sentences, and "Boxes" read as a name because it started a sentence with no verb.
- `tools/island_sim.py --gate`: all clear, 1000 players in 4.9 s.
- Whole suite: 2854 ran, 3 failed: the two known ones and the same clock flake as week 16's run, which passes alone.
- Read every line again out of order, and held it against week01.json: one eye, the cat sniffing, a squeak, Nori, the bonfire watched from inside, the slow blink that means hello.
Files: design/village/story/week17.json
Commit: 709a60b, and this one (the mark and the journal)
For the next session:
- One line I am proud of: "I sat on Tofu's box by mistake, and Tofu said sorry three times. I was the one sitting!" (day 115, oops).
- Tofu is "they". Tofu has not come out of the box in daylight yet. A tiny footprint by the box on day 119 says Tofu came out once at night.
- Neko sat on Tofu's lid on day 119. Neko still has not sat on your Smiski's head (that waits for week 24).
- Someone left a roll on Tofu's box on day 116. It was Mochi; week 18 (Tofu hides in a teacup at Mochi's) can say so.
- Nori's fish is as big as the island now (day 118). Week 21's tale has to top that.
- Three timing tests flake in a full run on this laptop (the slow clock in test_the_remote_keeps_a_record, the wake test in test_the_big_clock_grows_out_of_the_small_one). Both pass alone and touch no story file.

## STORY FS001, 2026-10-07 22:40
Outcome: The story hand (an agent Chris talks to) took over the story on branch `island/story-hand`. Chris picked new names, and weeks 1 to 17 now say them: the twins are Nav Nav and McGov, the guards Sir Gorran and Sir Tibb, the mayor is Dorbo, and the cat is TJ.
Proof:
- `tools/island_story_check.py`: "weeks 1 to 17 pass (119 days)" after the change. No line went over a limit.
- `tests.test_island_story`: 52 ran, all pass.
- Read all 17 weeks with the new names. One line said "They" near TJ (day 63 oops); it means the two of them, so it stays.
Files: design/village/story/week01.json to week17.json, cast.json, things.json, design/village/game/BACKLOG.md
Commit: this one
For the next session:
- Why `cast.json` still says Neko: `tests/test_island_story.py` writes "Neko" in its own lines and checks them against the real cast, and the story hand may not change a test. So `things.json` holds `"TJ": 1`, and item FS001 asks a builder to change the cast and the test together. The ids (`neko`, `pico`, `poco`, `lin`, `ko`, `dango`) do not change.
- Why `things.json` changed: only for the bridge above.
- TJ is "he". The written weeks mostly say "TJ" and no pronoun, so they read fine.
- "Nav Nav" is two words. It counts as two in the 14 words of a sentence.
- Chris's note on the giant TJ is item FS002 for a PLAN session. The story's part of it is the next commit.
- The draft of week 18 from the stopped story lane is not in this commit. It waits outside the repo until week 18 is written.

## STORY none, 2026-10-07 23:20
Outcome: Weeks 1 to 17 now hint at the giant TJ and carry Chris's Love Island nods, and Chris has a five-minute digest of the story (`STORY-SO-FAR.md`). Weeks 14 to 17 were read again as a tired player and fixed.
Proof:
- `tools/island_story_check.py`: "weeks 1 to 17 pass (119 days)".
- The test player and the island's tests run once for the whole story, after week 26 (see the last block).
Files: design/village/story/week01.json to week17.json, design/village/game/STORY-SO-FAR.md
Commit: this one
For the next session:
- The far hill (the giant TJ) so far, all in the morning news so every player sees it: it slept (day 7), it purred in the fog (day 37), it sneezed (day 74), it rolled over (day 110). It is "the far hill" or "a hill shaped like a cat"; never a name with a capital.
- The Love Island nods so far: day 2 "his type on cardboard", day 6 the fire pit, day 14 "Pull McGov for a chat", day 22 "I got a note!", day 23 "All your rolls in one basket", day 28 the gull "dumped from the island", day 34 "crack on", day 36 "Pull Nori for a chat", day 44 "Good grafting", day 50 "Stick, do not twist", day 67 "mugged off by a cat", day 83 "the ick", day 84 two lanterns "couple up", day 88 "loyal", day 113 "a bombshell on the beach", day 118 the fire pit. The show is never named: the check reads any capital word that is not a character as a fault.
- Fixed in weeks 14 to 17: day 95 a pep talk that needed a second read; day 114 "says its name is Tofu" read as your Smiski's name; day 114 evening now shows its step 7 voice ("I said boxes are allowed"); day 119 comfort now pays off Nori's wave at the window (day 6).

## STORY T057 to T065, 2026-10-07 22:49
Outcome: Weeks 18 to 26 have their words, so all 180 days are written. Tofu comes out and says hi to Mochi, your Smiski walks Luna home in the rain, couples up with Tofu for the boat race, keeps Nori's light, is voted keeper, writes a speech from your words, finds TJ in its old box, and on day 180 lights the lighthouse while the giant TJ blinks at the island.
Proof:
- `tools/island_story_check.py` before each week's commit: "weeks 1 to 26 pass (180 days)" at the end. The first drafts had 21 faults together, almost all sentences of 15 to 17 words; also "Practise" and "Hang" at the start of a line, which the word list does not hold.
- `tools/island_sim.py --gate` on all 26 weeks (be2a69e), inside the heavy-check lock: all clear, 1000 players in 6.2 s. `unittest` of `test_island*.py`: 230 ran, OK.
- Read months 5 and 6 straight through, in order. One line repeated its own moment (day 171 comfort) and was rewritten.
Files: design/village/story/week18.json to week26.json, design/village/story/plan.json (week 22's event said "Dango plans the feast"; it says Dorbo now, because Chris renamed the mayor), design/village/game/STORY-SO-FAR.md
Commit: 6fa856e (18), 34e0ff7 (19), 52e4af8 (20), d4b5153 (21), 10fbbee (22), 1e6a9bf (23), f6e08c7 (24), 11f8bc5 (25), be2a69e (26), and this one (the marks, the journal, the digest)
For the next session:
- Lines I am proud of: "Your feet stick out now. You grew." (day 148, laugh) and "The sea has no hill in it today. It looks too flat, like a bed with nobody in it." (day 164, great).
- Week 18 started from the stopped story lane's draft of 2026-10-07 08:20 and was polished; that draft in `jarvis-island-story` was left as it was.
- The giant TJ in months 5 and 6: it lifts an ear and blinks at your Smiski from Luna's tower (day 131), yawns with TJ (day 133), looks up at the lamp (day 144), breathes in time with TJ (day 147), is gone with TJ (days 162 to 166) and back the next dawn (day 167), blinks at the practice (day 173), and on day 180 lifts its head when the light finds it. Nori knows about it: his fish is "so big that only the far hill could eat it" (day 139). Nobody says the two are one cat.
- TJ sits on your Smiski's head first on day 166, in all three turns, as the bible wants. Before that, day 147 oops has him on its back, "close!".
- Paid off: Nori sent the helmet (day 139, he hums), Kabu's dry planks (day 135), Rail's "lean forward, bend your knees" (day 136), Rail sits alone at a feast (day 140, as at the picnic), Wasabi's lantern "for nobody" was for Mochi (day 161), Yuzu's walking stick (day 171), Nori's fish hat first seen with one eye (day 172), page four and the squeaky door (day 175), the doormat (day 177).
- Love Island nods in weeks 18 to 26: "type on paper" (124), "Pull Nav Nav for a chat" (123), "Is that a date?" (127), "head got turned" (128), "early days" (130), "couple up" (134), "it is what it is" (143, 177), "pull me for a chat" (146), "the votes are in", "the public has voted" (149), "the tables have turned" (151), "Wasabi has a type" (161), "the hideaway" (162), "grafted" (165), "not to make friends" (170).
- The speech (weeks 23 and 26) says "the things you said" in words that are the same for every player. Quoting a player's own answers is the rules' work, as the bible says.
- Tofu speaks in whole short sentences from week 20 on, and no baby talk.

## STORY none, 2026-10-07 22:50
Outcome: The story bible matches what Chris chose: the new names and pronouns (TJ is "he"), a section on TJ and the far hill, a rule for the Love Island nods, and the outlines of weeks 19, 20, 24 and 26 name the far hill and the coupling up.
Proof: `tools/island_story_check.py`: "weeks 1 to 26 pass (180 days)". No code or test reads BIBLE.md (grep of homectl, tools and tests).
Files: design/village/story/BIBLE.md, design/village/game/STORY-SO-FAR.md
Commit: this one
For the next session: the bible is the guide again. Chris's dated choices stay at the top of this journal.

## STORY none, 2026-10-07 23:35
Outcome: The builders know what TJ looks like. Chris's four photos of his cat are in `design/village/story/tj/`. FS003 (new) asks for the small cat in the square to be white with his black cap, back patch and black tail; it is drawn ginger today. FS002 now says the far hill has the same marks. The bible's TJ section says how he looks.
Proof: `tools/island_story_check.py`: "weeks 1 to 26 pass (180 days)". The photos were saved again without their phone data, at 768 by 1024 at most.
Files: design/village/story/tj/face.jpg, loaf-on-doormat.jpg, side.jpg, sitting.jpg (new, so the builders can look at him), design/village/story/BIBLE.md, design/village/game/BACKLOG.md (FS002 and the new FS003)
Commit: this one
For the next session: no story line names TJ's colours yet. A line can, now that he has them: the black cap, the black tail.
