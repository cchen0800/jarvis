"""Two calls to the same tool are usually one instruction, and they fight.

"Hey Jarvis, turn just the lamp on." The model did exactly the right thing and
sent two calls in one turn:

    set_light({"name": "all", "on": false})
    set_light({"name": "lamp", "on": true})

Every call in a turn ran through one `asyncio.gather`, so they raced. The
all-off landed second, the room went completely dark, and he said "Lamp's on;
everything else turned off."

Running everything in order would cost the thing the parallelism was for:
"dim the lights, put on jazz, and show the clock" is three different tools and
has no reason to be a four second relay. So it is one lane per tool name:
across lanes at once, within a lane in order.
"""
import asyncio
import unittest


from homectl import live


class Call:
    def __init__(self, name, tag):
        self.name, self.tag = name, tag
        self.args, self.id = {}, tag


class LanesTests(unittest.TestCase):

    def _run(self, calls, delays):
        order = []

        async def run_one(fc, loop):
            await asyncio.sleep(delays.get(fc.tag, 0))
            order.append(fc.tag)
            return (f"out:{fc.tag}", None)

        got = asyncio.run(live._run_in_lanes(calls, run_one, None))
        return order, got

    def test_same_tool_runs_in_the_order_it_was_asked(self):
        """The slow one first, so a race would show up as a swap."""
        calls = [Call("set_light", "all-off"), Call("set_light", "lamp-on")]
        order, _ = self._run(calls, {"all-off": 0.05, "lamp-on": 0.0})
        self.assertEqual(order, ["all-off", "lamp-on"])

    def test_different_tools_still_overlap(self):
        """The reason the gather was there. A relay would take 0.15s."""
        calls = [Call("set_light", "a"), Call("music", "b"), Call("tv", "c")]

        async def timed():
            start = asyncio.get_event_loop().time()

            async def run_one(fc, loop):
                await asyncio.sleep(0.05)
                return (fc.tag, None)

            await live._run_in_lanes(calls, run_one, None)
            return asyncio.get_event_loop().time() - start

        self.assertLess(asyncio.run(timed()), 0.12)

    def test_results_line_up_with_the_calls_that_made_them(self):
        """The model matches function responses to function calls by position,
        so a lane that reorders the results breaks the whole turn."""
        calls = [Call("set_light", "a"), Call("music", "b"),
                 Call("set_light", "c"), Call("tv", "d")]
        _, got = self._run(calls, {"a": 0.04, "b": 0.0, "c": 0.0, "d": 0.02})
        self.assertEqual([out for out, _ in got],
                         ["out:a", "out:b", "out:c", "out:d"])

    def test_one_call_still_works(self):
        _, got = self._run([Call("set_light", "only")], {})
        self.assertEqual(got, [("out:only", None)])

    def test_no_calls_at_all(self):
        self.assertEqual(self._run([], {})[1], [])

    def test_a_deferred_tool_keeps_its_pending_job(self):
        """_run_tool returns (reply, still_running). Losing the second half
        would silently drop every slow tool's late answer."""
        async def run_one(fc, loop):
            return ("started", f"job:{fc.tag}")

        got = asyncio.run(live._run_in_lanes(
            [Call("ask_brain", "q")], run_one, None))
        self.assertEqual(got, [("started", "job:q")])


if __name__ == "__main__":
    unittest.main()
