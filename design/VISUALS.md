# Visuals: what Jarvis draws when nobody asked

Chris, 2026-09-03: "how can we make the doodling for jarvis so much more
impressive". The answer was real light and real motion, not more shapes:
bloom and trails in WebGL first, then music, then a moving camera, then
forms that never repeat.

The renderer is `ui/src/shape.js` (three.js, bloom, afterimage trails). The
data contract with `homectl/shape.py` did not change: the model still sends
names, sizes, colours and spins, and the page owns every frame.

## The research prompt

Chris runs this in a deep-research tool to find what other people are doing.
Paste it whole.

---

I am building the idle screen of a home AI assistant that owns a 65-inch OLED
TV in a dark bedroom. When nobody is talking to it, it draws generative 3D
visuals on black, the way visuals run behind a DJ at a rave or a Boiler Room
set. I want to find the techniques, tools, and open-source code that make
those visuals look expensive, and how people are using AI to make or drive
them. Research the whole landscape, then give me a ranked, opinionated answer.

Constraints of my system, so the advice fits:

- It runs in a WebKit browser (WKWebView on a Mac Mini, M-series), fullscreen
  on a 4K TV, and must hold 60 fps while a React page animates underneath.
  So: WebGL / WebGPU / three.js / raw GLSL, not Unity, Unreal, TouchDesigner
  or Notch at runtime. Those tools are fine as sources of technique.
- Everything is light on pure black. No frames, no cards, no ground plane
  unless it is part of the piece. Additive blending, bloom, glow.
- An LLM (Claude) decides WHAT to draw and sends data only: shape names,
  colours, sizes, spin, math expressions for a surface or a curve. The page
  owns the camera, the shading and every frame. The model never sends code
  or shaders at runtime. I am open to the model writing shaders OFFLINE and
  me curating them into a library.
- Music plays in the room from Spotify through the same Mac. I can get the
  raw audio stream, so beat, energy and spectrum are available to the page.
- A person may talk to it at any time, and the visual should be able to react
  to voice (listening, thinking, speaking).

What I want to learn, in this order:

1. **What makes rave and VJ visuals read as "expensive".** Bloom, chromatic
   aberration, feedback and trails, depth of field, film grain, dithering,
   volumetric light, motion blur, tone mapping, colour grading. For each:
   what it does to the eye, a cheap real-time way to do it in WebGL, and a
   reference implementation (three.js post-processing, pmndrs postprocessing,
   Shadertoy, custom).
2. **Generative 3D forms that never repeat.** Superformula and supershapes,
   strange attractors (Lorenz, Aizawa, Thomas, Halvorsen), signed-distance
   raymarching (fractals, Mandelbulb, Menger, domain repetition), metaballs
   and marching cubes, L-systems, reaction-diffusion, flow fields, curl
   noise, GPU particle systems (compute in fragment shaders or WebGPU), point
   clouds, wireframe-to-solid morphs. Which ones run at 60 fps in a browser
   at 4K and which do not.
3. **Audio-reactive design.** How VJs map beat, onset, bass energy, and
   spectral centroid to camera cuts, scale, colour and particle bursts
   without it looking like a 2005 media player visualizer. Onset detection
   and BPM tracking in the browser or in Python. Examples of tasteful mapping.
4. **Camera and choreography.** Dolly, orbit, fly-through, cut-on-the-beat,
   slow zoom with a pull-focus, the "infinite tunnel" and "endless zoom"
   tricks, easing curves that feel cinematic rather than mechanical.
5. **How people are using AI for live visuals right now.** Real-time
   diffusion (StreamDiffusion, SDXL Turbo, LCM) driven by audio or a camera;
   TouchDesigner plus ComfyUI pipelines; LLMs writing GLSL shaders (which
   models, what prompting, how they verify); AI-generated 3D assets
   (Gaussian splats, NeRFs, text-to-3D) shown in the browser; latent-space
   walks synced to music; style transfer over a live render. For each: is it
   feasible on one Mac Mini at 60 fps, or is it offline-only.
6. **The best open-source starting points.** Repos, demos, Shadertoy authors,
   and studios to study: three.js examples, pmndrs, Inigo Quilez, Yuri
   Artiukh, Bruno Simon, Refik Anadol, Ryoji Ikeda, Universal Everything,
   Hydra, VEDA, cables.gl, Notch and TouchDesigner tutorials whose
   techniques port to GLSL. Give me links and a one-line "steal this from
   it" for each.
7. **Voice-reactive ambient AI visuals.** How Siri, Alexa, Gemini Live, the
   Humane pin, Rabbit R1 and art projects visualise "listening", "thinking"
   and "speaking" with abstract 3D forms, and what people find beautiful
   versus corporate.

Output format:

- Start with the ten highest-payoff techniques for MY constraints, ranked,
  each with: what it looks like, why it reads as expensive, cost in frame
  time, the best reference implementation link, and a one-paragraph sketch
  of how to build it in three.js.
- Then a section per topic above, concise, with links.
- Then a list of common mistakes that make generative visuals look cheap
  (I want to avoid them).
- Prefer sources from 2023 onwards for the AI parts. Prefer working code over
  articles. Flag anything that needs WebGPU rather than WebGL, since WebKit
  support is uneven.
- Be opinionated. Tell me what to build first.

---

## What is built (2026-09-03)

- `ui/src/shape.js` moved from Canvas 2D to three.js. Bloom (UnrealBloomPass),
  afterimage trails, a slow orbiting camera with a breathing dolly, the same
  geometry builders and the same object grammar.
- `ui/lab.html` shows every idle recipe in a loop for tuning, with no server.
  `npm run dev` in `ui/`, then open `/lab.html`.

- `city`, the first generator (2026-09-03). The model sends knobs and a seed
  (blocks, height, density, lights, traffic, fly: street, skyline, orbit)
  and the page lays out towers, streets, windows and traffic. Chris on the
  first look: "should not be glowing like that, it should allow me to see
  the details inside of it", so a city is drawn crisp: bloom only on the
  point lights, thin lines, almost no trail. That is the rule for anything
  with structure.

## Generators and figures: how a cat gets drawn

Two mechanisms, both data only:

- **A generator with knobs** for things that are patterns: city, forest,
  terrain, crowd. Cheap, never the same twice. The city is the first.
- **A figure library** for characters. A rigged low-poly mesh with clips
  (walk, sit, stretch), drawn as crisp wireframe. `{"kind":"figure",
  "name":"cat","do":"stretch"}`. First ones from free CC0 glTF models; later
  ones Claude builds offline in the lab and we curate in. An unknown figure
  goes to the overnight queue: "I do not know how to draw that yet, I will
  learn it tonight."

## Not built yet, in order

1. The figure library and the cat.
2. Music: beat and energy from the librespot stream to the page.
3. Camera choreography: cuts and fly-throughs on the beat.
4. New form families: superformula, attractors, raymarched SDFs.
5. Evolve during the hold: morph into the next form every 30 to 45 s.
