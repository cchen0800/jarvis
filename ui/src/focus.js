import { createContext, useContext } from 'react'

/* ===========================================================================
   THE FOCUS ANCHOR

   Calling Jarvis used to float a second orb over the OS. It does not any more:
   the face the current screen already draws is the one that lights up, and the
   rest of the deck goes soft behind it.

   That needs one fact to cross a module boundary. The veil lives in Shell.jsx.
   The orb lives inside whichever screen is up. This context is the seam: a
   screen puts the ref on its face, Shell measures it, and the veil cuts its
   hole there. A screen that draws no face registers nothing, and Shell then
   renders no veil rather than fogging a screen with nothing to look at.
   =========================================================================== */
export const FocusAnchorContext = createContext(null)

/* Returns a ref callback. Put it on the element the veil must keep sharp.
   One element per screen: the last one to mount wins. */
export function useFocusAnchor() {
  return useContext(FocusAnchorContext)
}
