"""The loop: see, decide, act, see again.

Runs on the Claude Agent SDK, the same way brain.py does, so it uses the
login this machine already has and no key of its own. The hands are handed
to the model as in-process tools; the model never sees a URL builder, a
password field or a confirm flag, because those are refused in the room's
routes and the refusal comes back as a plain answer it can only report.

One job, one session. A session ends when the model calls `done` or
`stuck`, when the budget is spent, when Chris says stop, or when the model
simply finishes talking. In every case the job carries the end.
"""
from __future__ import annotations

import asyncio
import base64
import json
import time

from .. import config
from . import act, ceremony, job as jobs, policy, see, skills

DEFAULT_MODEL = "claude-opus-5"
# Turns are the model's own count of assistant messages, not our steps, and
# a turn can hold several tool calls. Room for a step budget plus the talk
# around it.
TURN_SLACK = 12


def _cwd() -> str:
    from pathlib import Path
    home = Path.home() / "context"
    return str(home if home.is_dir() else config.APP_DIR)


# How long the model session may take to come up. It used to be forever:
# a bundled CLI that never answered was a job with zero steps and no error.
CONNECT_S = 45.0


def _model() -> str:
    try:
        from .. import settings
        return str(settings.get("pilot_model") or DEFAULT_MODEL)
    except Exception:
        return DEFAULT_MODEL


def run(job: dict) -> None:
    """Work one job to its end. Blocks; job.py runs it on a thread.

    A skill that can play the whole job by itself (a game solver) does,
    and the model is never started: that is the difference between four
    moves a second and one every four."""
    skill = skills.pick(job["goal"], job.get("skill", ""))
    if callable(getattr(skill, "play", None)):
        job["skill"] = getattr(skill, "NAME", "skill")
        job["model"] = "none"
        skill.play(job)
        return
    asyncio.run(_run(job))


def _text(s: str) -> dict:
    return {"content": [{"type": "text", "text": s}]}


def _first_sentence(s: str) -> str:
    s = " ".join((s or "").split())
    for stop in (". ", "! ", "? "):
        if stop in s:
            return s.split(stop, 1)[0] + stop.strip()
    return s[:160]


async def _run(job: dict) -> None:
    from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions,
                                  ClaudeSDKClient, ResultMessage, TextBlock,
                                  ToolUseBlock, create_sdk_mcp_server, tool)

    skill = skills.pick(job["goal"], job.get("skill", ""))
    job["skill"] = getattr(skill, "NAME", "generic")
    job["model"] = _model()

    # ---- the hands, as tools ------------------------------------------------
    # Each one notes what it is doing on the job (for the bar and the
    # heartbeat), runs the act, and answers with the outcome AND the page as
    # it now is, so the model does not need a second call to see the result.

    def gate() -> str:
        """Why the model must wrap up now, or ""."""
        return jobs.over_budget(job)

    def finished() -> bool:
        return job["status"] != "running"

    def answer(line: str, out: dict, with_page: bool = True,
               act_row: dict | None = None) -> dict:
        jobs.note(job, line, act_row)
        parts = [f"RESULT: {see.outcome(out)}"]
        if out.get("needs_confirm"):
            parts.append("This needs Chris to say yes out loud. You cannot "
                         "confirm it. Call `stuck` with what he must confirm.")
        if with_page:
            parts.append(see.describe(act.read(full=True)))
        why = gate()
        if why:
            parts.append(f"BUDGET SPENT ({why}). Call `done` or `stuck` now "
                         "with what you have.")
        return _text("\n".join(parts))

    def refused_if_over() -> dict | None:
        if finished():
            return _text("The job is over. Say nothing more.")
        why = gate()
        acts = sum(1 for s in job["steps"] if s.get("act"))
        if why and acts >= job["max_steps"] + 3:
            jobs.end(job, "failed", summary=f"ran out: {why}")
            return _text("The job is over: the budget is spent.")
        return None

    @tool("look", "The page as text AND a photograph. Use when the meaning "
                  "is in the layout. Costs more than `read`.", {})
    async def t_look(args):
        if (r := refused_if_over()):
            return r
        jobs.note(job, "looking at the page", {"do": "look"})
        meta, jpeg = act.photo()
        content = [{"type": "text", "text": see.describe(act.read(full=True))}]
        if jpeg:
            content.append({"type": "image", "data": base64.b64encode(jpeg).decode(),
                            "mimeType": "image/jpeg"})
        else:
            content.append({"type": "text", "text": f"(no photograph: {meta.get('why', '')})"})
        return {"content": content}

    @tool("read", "The page as text: address, headings, visible words, and "
                  "every element with a handle and a place.", {})
    async def t_read(args):
        if (r := refused_if_over()):
            return r
        return answer("reading the page", {"ok": True}, act_row={"do": "read"})

    @tool("open", "Open a web address on the screen.", {"url": str})
    async def t_open(args):
        if (r := refused_if_over()):
            return r
        url = str(args.get("url", "")).strip()
        out = act.open(url)
        return answer(f"opening {url.split('//')[-1][:40]}", out,
                      act_row={"do": "open", "url": url})

    @tool("search", "Search a named site and show the results. site: google, "
                    "youtube, images, news, maps, wikipedia.",
          {"site": str, "what": str})
    async def t_search(args):
        if (r := refused_if_over()):
            return r
        out = act.search(str(args.get("site", "google")), str(args.get("what", "")))
        return answer(f"searching {args.get('site')} for {str(args.get('what', ''))[:30]}",
                      out, act_row={"do": "search", **{k: str(v) for k, v in args.items()}})

    @tool("click", "Click an element by its handle from the latest read.",
          {"ref": str})
    async def t_click(args):
        if (r := refused_if_over()):
            return r
        ref = str(args.get("ref", "")).strip()
        out = act.click(ref)
        if out.get("needs_confirm"):
            # The room's gate reads words; the policy reads the tier. A
            # control that only navigates ("Proceed to checkout") is free
            # here, and is clicked without a question.
            label, url = out.get("label", ""), act.read(full=False).get("url", "")
            if policy.tier(label, url) == "free":
                out = act.click(ref, confirm=True)
        return answer(f"clicking {out.get('clicked') or ref}", out,
                      act_row={"do": "click", "ref": ref, "clicked": out.get("clicked", "")})

    @tool("click_at", "Click a point: x across and y down, as fractions of the "
                      "view, 0 to 1. For what the read does not list.",
          {"x": float, "y": float})
    async def t_click_at(args):
        if (r := refused_if_over()):
            return r
        x, y = float(args.get("x", 0.5)), float(args.get("y", 0.5))
        out = act.click_at(x, y)
        return answer(f"clicking {out.get('clicked') or 'a point'}", out,
                      act_row={"do": "click_at", "x": x, "y": y,
                               "clicked": out.get("clicked", "")})

    @tool("type", "Type into a field by its handle. enter presses Enter after.",
          {"ref": str, "text": str, "enter": bool})
    async def t_type(args):
        if (r := refused_if_over()):
            return r
        ref, text = str(args.get("ref", "")), str(args.get("text", ""))
        out = act.type(ref, text, enter=bool(args.get("enter")))
        return answer(f"typing {text[:30]!r}", out,
                      act_row={"do": "type", "ref": ref, "text": text[:60],
                               "enter": bool(args.get("enter"))})

    @tool("key", "Press keys: ArrowLeft ArrowUp Enter Escape Tab Space "
                 "Backspace PageDown, or a chord like cmd+a. text types into "
                 "what has focus.", {"keys": str, "text": str})
    async def t_key(args):
        if (r := refused_if_over()):
            return r
        keys, text = str(args.get("keys", "")), str(args.get("text", ""))
        out = act.key(keys, text)
        return answer(f"pressing {keys or text[:20]}", out,
                      act_row={"do": "key", "keys": keys, "text": text[:40]})

    @tool("scroll", "Scroll: down, up, top or bottom.", {"to": str})
    async def t_scroll(args):
        if (r := refused_if_over()):
            return r
        to = str(args.get("to", "down"))
        out = act.scroll(to)
        return answer(f"scrolling {to}", out, act_row={"do": "scroll", "to": to})

    @tool("scroll_to", "Scroll until words on the page are in view.", {"text": str})
    async def t_scroll_to(args):
        if (r := refused_if_over()):
            return r
        text = str(args.get("text", ""))
        out = act.scroll_to(text=text)
        return answer(f"going to {text[:30]!r}", out,
                      act_row={"do": "scroll_to", "text": text[:60]})

    @tool("find", "Every element whose words contain the text, with handles.",
          {"text": str})
    async def t_find(args):
        if (r := refused_if_over()):
            return r
        text = str(args.get("text", ""))
        out = act.find(text)
        return answer(f"looking for {text[:30]!r}", out, with_page=False,
                      act_row={"do": "find", "text": text[:60],
                               "count": out.get("count", 0)})

    @tool("wait", "Wait up to seconds for words to appear on the page.",
          {"text": str, "seconds": float})
    async def t_wait(args):
        if (r := refused_if_over()):
            return r
        text = str(args.get("text", ""))
        secs = float(args.get("seconds") or 8)
        out = act.wait(text=text, seconds=min(20.0, secs))
        return answer(f"waiting for {text[:30]!r}", out,
                      act_row={"do": "wait", "text": text[:60]})

    @tool("back", "Go back one page.", {})
    async def t_back(args):
        if (r := refused_if_over()):
            return r
        out = act.back()
        return answer("going back", out, act_row={"do": "back"})

    @tool("select", "Choose an option in a dropdown by its words.",
          {"ref": str, "option": str})
    async def t_select(args):
        if (r := refused_if_over()):
            return r
        ref, option = str(args.get("ref", "")), str(args.get("option", ""))
        out = act.select(ref, option)
        return answer(f"choosing {option[:30]!r}", out,
                      act_row={"do": "select", "ref": ref, "option": option[:40]})

    def label_of(ref: str) -> tuple[str, str]:
        page = act.read(full=False)
        for e in page.get("elements") or []:
            if e.get("ref") == ref:
                return e.get("label") or "", page.get("url") or ""
        return "", page.get("url") or ""

    @tool("confirm_click", "Click something that came back needs_confirm, "
                           "after asking Chris out loud. question: what you "
                           "are asking, naming the thing and its price, under "
                           "twenty words. Not for placing an order.",
          {"ref": str, "question": str})
    async def t_confirm_click(args):
        if (r := refused_if_over()):
            return r
        ref = str(args.get("ref", "")).strip()
        question = str(args.get("question", "")).strip()[:200]
        label, url = label_of(ref)
        if policy.tier(label, url) == "ceremony":
            return answer("that is an order button", {"ok": False,
                          "why": f"{label!r} places an order. Use place_order on the review page."},
                          with_page=False, act_row={"do": "confirm_click", "ref": ref, "refused": "ceremony"})
        if not question:
            question = f"Click {label or ref}?"
        yes = await asyncio.to_thread(ceremony.ask, job, question)
        if not yes.get("ok"):
            return answer("he did not say yes", {"ok": False, "why": yes.get("why", "no")},
                          with_page=False, act_row={"do": "confirm_click", "ref": ref, "yes": False})
        out = act.click(ref, confirm=True)
        return answer(f"clicking {out.get('clicked') or label}", out,
                      act_row={"do": "confirm_click", "ref": ref, "yes": True,
                               "clicked": out.get("clicked", "")})

    @tool("place_order", "On the review page only, the one showing the order "
                         "total, the address and the card. Reads the order "
                         "back to Chris from the page, waits for his yes under "
                         "his spending caps, clicks the order button, and "
                         "reports the order number. items: the things being "
                         "bought, in a few words.",
          {"items": str})
    async def t_place_order(args):
        if (r := refused_if_over()):
            return r
        items = str(args.get("items", "")).strip()[:120]
        page = act.read(full=True)
        visible = see._strip_fence(page.get("visible") or "") + "\n" + see._strip_fence(page.get("text") or "")
        order = ceremony.read_order(visible)
        if order.get("total") is None:
            return answer("no total on this page", {"ok": False,
                          "why": "this page shows no order total; go to the review page first"},
                          with_page=False, act_row={"do": "place_order", "refused": "no total"})
        may = policy.may_buy(order["total"])
        if not may.get("ok"):
            jobs.note(job, "buying refused")
            act.say("I can't place that: " + may["why"])
            return answer("buying refused", {"ok": False, "why": may["why"]},
                          with_page=False, act_row={"do": "place_order", "refused": may["why"]})
        button = None
        for phrase in ("place your order", "place order", "buy now", "pay now",
                       "complete purchase", "submit order", "confirm and pay"):
            f = act.find(phrase)
            for e in f.get("found") or []:
                if policy.tier(e.get("label", ""), page.get("url", "")) == "ceremony":
                    button = e
                    break
            if button:
                break
        if not button:
            return answer("no order button", {"ok": False,
                          "why": "no button here places an order"},
                          with_page=False, act_row={"do": "place_order", "refused": "no button"})
        question = ceremony.read_back(order, items)
        if may.get("needs_amount"):
            question += f" It is over your limit, so say the amount too: yes, buy it for {order['total']:.0f}."
        yes = await asyncio.to_thread(ceremony.ask, job, question, order["total"],
                                      bool(may.get("needs_amount")), 60.0)
        if not yes.get("ok"):
            act.say("Not placing it. " + (yes.get("why") or ""))
            return answer("he did not say yes", {"ok": False, "why": yes.get("why", "no")},
                          with_page=False, act_row={"do": "place_order", "yes": False})
        out = act.click(button["ref"], confirm=True)
        if not out.get("ok"):
            return answer("the order click failed", out, with_page=False,
                          act_row={"do": "place_order", "yes": True, "clicked": False})
        act.wait(text="order", seconds=12)
        after = act.read(full=True)
        seen = see._strip_fence(after.get("visible") or "") + "\n" + see._strip_fence(after.get("text") or "")
        number = ceremony.order_number(seen)
        words = ((job.get("waiting") or {}).get("words") if job.get("waiting") else "") or "yes"
        host = (page.get("url") or "").split("/")[2] if "//" in (page.get("url") or "") else ""
        rec = policy.record(order["total"], items, number, words, site=host)
        act.say(f"Order placed. {('Number ' + number + '.') if number else ''}")
        return answer(f"order placed {number}",
                      {"ok": True, "order": number, "total": order["total"],
                       "filed": rec.get("filed", "")},
                      act_row={"do": "place_order", "yes": True, "order": number,
                               "total": order["total"]})

    @tool("done", "The goal is met. summary: what you found or did, complete "
                  "and plain. say: one spoken sentence for Chris, under "
                  "fifteen words, the answer itself.",
          {"summary": str, "say": str})
    async def t_done(args):
        if finished():
            return _text("Already over.")
        jobs.end(job, "done", summary=str(args.get("summary", "")),
                 say=str(args.get("say", "")))
        return _text("Recorded. Say nothing more.")

    @tool("stuck", "The goal cannot be met from here. why: what happened. "
                   "needs: what Chris has to do or say, in one sentence.",
          {"why": str, "needs": str})
    async def t_stuck(args):
        if finished():
            return _text("Already over.")
        jobs.end(job, "stuck", summary=str(args.get("why", "")),
                 say=str(args.get("needs", "")), needs=str(args.get("needs", "")))
        return _text("Recorded. Say nothing more.")

    tools = [t_look, t_read, t_open, t_search, t_click, t_click_at, t_type,
             t_key, t_scroll, t_scroll_to, t_find, t_wait, t_back, t_select,
             t_confirm_click, t_place_order, t_done, t_stuck]
    server = create_sdk_mcp_server("pilot", tools=tools)
    allowed = [f"mcp__pilot__{t.name}" for t in tools]

    system = (skills.generic.PROMPT
              + (f"\n\nABOUT THIS SITE\n{skill.PROMPT}"
                 if skill is not skills.generic and getattr(skill, "PROMPT", "")
                 else ""))
    opts = ClaudeAgentOptions(
        model=job["model"],
        system_prompt=system,
        mcp_servers={"pilot": server},
        allowed_tools=allowed,
        disallowed_tools=["Bash", "Read", "Write", "Edit", "MultiEdit", "Glob",
                          "Grep", "WebSearch", "WebFetch", "Task", "Agent",
                          "NotebookEdit", "TodoWrite"],
        permission_mode="bypassPermissions",
        max_turns=job["max_steps"] + TURN_SLACK,
        # The brain's own working directory, not a fresh one. On the Mini a
        # session started in an untrusted folder hung at start with nothing
        # in any log; ~/context is where the brain already runs.
        cwd=_cwd(),
    )

    # The first picture rides in the prompt, so the first turn is a
    # decision rather than a request to look.
    first = see.describe(act.read(full=True))
    prompt = (f"GOAL from Chris: {job['goal']}\n\n"
              f"The screen right now:\n{first}\n\n"
              "Begin. If no page is open, `open` or `search` first.")

    last_text = ""
    started = time.time()

    async def watchdog(client):
        # The hard stop: the budget in the tools is polite, this is not.
        limit = job["max_seconds"] + 30
        while job["status"] == "running" and time.time() - started < limit:
            await asyncio.sleep(1.0)
            if job.get("stop_asked"):
                break
        if job["status"] == "running":
            try:
                await client.interrupt()
            except Exception:
                pass

    client = ClaudeSDKClient(opts)
    jobs.note(job, "starting the model")
    try:
        await asyncio.wait_for(client.connect(), CONNECT_S)
    except asyncio.TimeoutError:
        jobs.end(job, "failed",
                 summary=f"the model session did not start in {int(CONNECT_S)}s "
                         f"(model {job['model']}, cwd {_cwd()})",
                 say="I couldn't start the model.")
        try:
            await client.disconnect()
        except Exception:
            pass
        return
    except Exception as e:
        jobs.end(job, "failed", summary=f"the model session failed to start: "
                                        f"{type(e).__name__}: {e}")
        return
    try:
        dog = asyncio.create_task(watchdog(client))
        await client.query(prompt)
        async for msg in client.receive_response():
            if isinstance(msg, AssistantMessage):
                for block in msg.content:
                    if isinstance(block, TextBlock) and block.text.strip():
                        last_text = block.text.strip()
                        jobs.note(job, _first_sentence(last_text)[:80])
                    elif isinstance(block, ToolUseBlock):
                        pass
            elif isinstance(msg, ResultMessage):
                # An error from the API is not a result. "529 Overloaded"
                # came back as a finished job with the error as its summary.
                text = (msg.result or "").strip()
                if msg.is_error or text.startswith("API Error"):
                    if job["status"] == "running":
                        jobs.end(job, "failed", summary=text[:300] or "the model failed",
                                 say="The model is having trouble; try again in a minute.")
                break
            if job["status"] != "running" and job.get("stop_asked"):
                break
        dog.cancel()
    except Exception as e:
        if job["status"] == "running":
            jobs.end(job, "failed", summary=f"the model session failed: "
                                            f"{type(e).__name__}: {e}")
        return
    finally:
        # Whatever happened, no CLI is left behind holding a session.
        try:
            await client.disconnect()
        except Exception:
            pass

    if job["status"] == "running":
        if job.get("stop_asked"):
            jobs.end(job, "stopped", summary=job["stop_asked"],
                     say="Stopped.")
        elif last_text.startswith("API Error"):
            jobs.end(job, "failed", summary=last_text[:300],
                     say="The model is having trouble; try again in a minute.")
        else:
            # It finished talking without calling done. Its last words are
            # the closest thing to a result.
            jobs.end(job, "done", summary=last_text[:600],
                     say=_first_sentence(last_text)[:160])


def result_line(job: dict) -> str:
    """One sentence the room can say about how a job ended."""
    st = job.get("status")
    if st == "done":
        return job.get("say") or _first_sentence(job.get("summary", "")) or "Done."
    if st == "stuck":
        return job.get("needs") or job.get("summary") or "I got stuck."
    if st == "stopped":
        return "Stopped."
    return job.get("summary") or "It failed."


def describe_for_tool(status: dict) -> dict:
    """What the voice gets back when it asked for a job and it ended."""
    return {"ok": status.get("status") == "done",
            "status": status.get("status"),
            "summary": status.get("summary", ""),
            "say": status.get("say") or status.get("needs") or "",
            "needs": status.get("needs", ""),
            "steps": status.get("steps", 0),
            "for_s": status.get("for_s", 0),
            "json": json.dumps(status.get("recent", []))[:600]}
