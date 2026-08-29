"""Who holds the microphone right now.

One room, one open microphone. Two hot microphones double-trigger the wake
word and hear each other, so exactly one connected phone is the ears and
every other phone watches.

Three ways to hold it, strongest first:

1. **A borrower.** Any phone using the app can take the microphone from its
   Talk screen. That is an explicit tap, so it outranks the standing
   arrangement. It cannot strand the room, because the claim lives only as
   long as that page is open: close the app, background it, or lock the
   phone, and the microphone goes home on its own.
2. **The Mini's own microphone.** A USB mic on the Mini holds the room
   whenever nobody borrows. It counts only once real sound proves macOS
   granted the permission, because a denied microphone returns silence
   rather than an error.
3. **The pinned phone.** ``settings.mic_device``, the phone in the dock. This
   is the standing arrangement, and the microphone always returns here.

The newest borrower wins, so a second phone taking the microphone is a
handover and not an argument.

A pin that names an absent phone leaves nobody listening. That is deliberate:
the alternative hands a bedroom microphone to whichever page happens to be
open, which is how the docked phone used to lose the role silently.

With no pin at all, the first phone to connect is the ears. That is what
makes a fresh install work before anyone configures anything.
"""
from __future__ import annotations

LOCAL_ID = "local-mic"


def holder(claims, pinned: str = "") -> str | None:
    """Return the id of the phone that should hold the microphone.

    `claims` is the connected sessions in connection order. Each one is a
    mapping with an `id`, a `borrowing` flag, a `ready` flag that is False
    while a microphone has not yet proved it can hear, and a `live` flag that
    is False once it has been seen to stop sending audio. `pinned` is
    ``settings.mic_device``. Returns None when nobody should listen.

    Liveness outranks every claim, including the pin. A client that cannot
    hear must not be able to hold the microphone away from one that can.
    """
    ready = [c for c in claims if c.get("ready", True) and c.get("id")]

    # A microphone that is not delivering audio does not get to hold the room's
    # ear, whatever it claimed. BurseStage was pinned as the microphone with a
    # permission it had never been granted: it held the role, every other ear
    # in the house was demoted to viewer and had its audio dropped, and nothing
    # anywhere said so. The room was deaf and every signal read healthy.
    #
    # `live` is False only for a client we have actually watched go quiet, so a
    # page that just connected is still eligible while it proves itself. If
    # nobody is live, fall back to the full set rather than choosing nobody:
    # going deaf on purpose is worse than listening to a silent client.
    live = [c for c in ready if c.get("live", True)]
    pool = live or ready

    borrowers = [c["id"] for c in pool if c.get("borrowing")]
    if borrowers:
        return borrowers[-1]

    ids = [c["id"] for c in pool]
    if LOCAL_ID in ids:
        return LOCAL_ID
    if pinned:
        if pinned in ids:
            return pinned
        # The pin names a device that is connected and not hearing. A
        # preference must not be able to silence a client that can actually
        # hear, so it yields. If the pinned device is not here at all the pin
        # still holds and nobody stands in for it, which is the original rule.
        here = {c["id"] for c in ready}
        return ids[0] if (pinned in here and ids) else None
    return ids[0] if ids else None
