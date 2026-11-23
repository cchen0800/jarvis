// The app tiles wear the theme (Chris, 2026-11-22). Shared by the bedroom TV
// (tvos/os.js), the living room TV (livingroom/public/app.js) and the phone
// (web/remote.js). The looks are in skins-data.js (tools/theme_skins.mjs),
// the styles in skins.css.
//
//   JarvisSkins.dress(face, appId, base)  make a tile's face ready to wear a look
//   JarvisSkins.wear(root, sceneId)       wear the look of this theme or scene,
//                                         or none (the brand tiles) for an
//                                         unknown one, such as the photos
//
// `base` is where the one-colour logos are (/tvos/logos/marks/ on the Mini,
// /logos/marks/ on the P3). A logo that does not load leaves an empty tile,
// so a tile whose mark fails goes back to its brand logo.
(() => {
  const hash = s => { let h = 0; for (const c of s) h = (h * 31 + c.charCodeAt(0)) >>> 0; return h; };
  const VARS = ['--sk-bg', '--sk-ink', '--sk-acc', '--sk-ink2', ...[0, 1, 2, 3].flatMap(i => ['--sk-b' + i, '--sk-k' + i])];
  let worn = null;
  function dress(face, id, base) {
    face.classList.add('skin-tile');
    face.dataset.n = String(hash(id) % 4);
    if (face.querySelector(':scope > .skin-mark')) return face;
    const url = base + encodeURIComponent(id) + '.png';
    const mark = document.createElement('i');
    mark.className = 'skin-mark';
    mark.setAttribute('aria-hidden', 'true');
    mark.style.setProperty('--mark', `url("${url}")`);
    // A mask that fails to load draws nothing: test it once, and on a miss
    // the tile keeps its brand logo.
    const probe = new Image();
    probe.onerror = () => { mark.remove(); face.classList.remove('skin-tile'); };
    probe.src = url;
    face.prepend(mark);
    return face;
  }
  function wear(root, scene) {
    const k = (window.JARVIS_SKINS || {})[scene] || null;
    const key = k ? scene : null;
    if (key === worn && root.dataset.skinFor === (key || '')) return k;
    worn = key;
    for (const v of VARS) root.style.removeProperty(v);
    if (!k) { delete root.dataset.skin; delete root.dataset.skinFor; return null; }
    root.style.setProperty('--sk-bg', k.bg);
    root.style.setProperty('--sk-ink', k.ink);
    root.style.setProperty('--sk-acc', k.acc);
    if (Array.isArray(k.ink2)) k.ink2.forEach(([b, c], i) => { root.style.setProperty('--sk-b' + i, b); root.style.setProperty('--sk-k' + i, c); });
    else if (k.ink2) root.style.setProperty('--sk-ink2', k.ink2);
    root.dataset.skin = k.s;
    root.dataset.skinFor = scene;
    return k;
  }
  window.JarvisSkins = {dress, wear};
})();
