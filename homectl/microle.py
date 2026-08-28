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
    mapping with an `id`, a `borrowing` flag, and a `ready` flag that is
    False while a microphone has not yet proved it can hear. `pinned` is
    ``settings.mic_device``. Returns None when nobody should listen.
    """
    ready = [c for c in claims if c.get("ready", True) and c.get("id")]
    borrowers = [c["id"] for c in ready if c.get("borrowing")]
    if borrowers:
        return borrowers[-1]

    ids = [c["id"] for c in ready]
    if LOCAL_ID in ids:
        return LOCAL_ID
    if pinned:
        return pinned if pinned in ids else None
    return ids[0] if ids else None
