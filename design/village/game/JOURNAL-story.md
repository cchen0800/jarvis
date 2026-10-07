# The journal of the story lane

Every session of the story lane adds one block at the end. The main lane's
journal is `JOURNAL.md`, and the blocks for weeks 1 and 2 are there.

## For Chris

Questions only Chris can answer, one line each, with the answer the loop
built to. (None from the story lane yet.)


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
