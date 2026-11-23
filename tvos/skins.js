// The app tiles wear the theme (Chris, 2026-11-22). Shared by the bedroom TV
// (tvos/os.js), the living room TV (livingroom/public/app.js) and the phone
// (web/remote.js). The looks are in skins-data.js (tools/theme_skins.mjs),
// the styles in skins.css.
//
//   JarvisSkins.dress(face, appId, base)  make a tile's face ready to wear a look
//   JarvisSkins.wear(root, sceneId)       wear the look of this theme or scene,
//                                         or none (the brand tiles) for an
//                                         unknown one, such as the photos
//   JarvisSkins.row()                     the TV row's sizes now: {step, view,
//                                         w, lead}, for the page's slide
//
// `base` is where the one-colour logos are (/tvos/logos/marks/ on the Mini,
// /logos/marks/ on the P3). A logo that does not load leaves an empty tile,
// so a tile whose mark fails goes back to its brand logo.
//
// The layout varies with the theme too (Chris, 2026-11-22: "modify the
// layout and make it vary for each theme"). A look's `l` names the tile's
// shape, where across the screen the row sits (the whole width, or a shorter
// row at the left, centre or right) and whether it sits at the bottom or a
// little higher. Both TVs are laid out at 1920x1080, so the sizes are pixels
// of that stage. The phone reads only the shape.
(() => {
  const hash = s => { let h = 0; for (const c of s) h = (h * 31 + c.charCodeAt(0)) >>> 0; return h; };
  const VARS = ['--sk-bg', '--sk-ink', '--sk-acc', '--sk-ink2', ...[0, 1, 2, 3].flatMap(i => ['--sk-b' + i, '--sk-k' + i])];
  // A tile's width, height and the gap after it, for each shape.
  const SHAPE = {wide: [256, 144, 24], small: [208, 117, 22], square: [176, 176, 28], tall: [152, 224, 26], round: [176, 176, 32]};
  const ROW_VARS = ['--tile-w', '--tile-h', '--tile-gap', '--row-left', '--row-width', '--row-pad', '--row-view',
    '--row-bottom', '--row-box-h', '--fade-l', '--fade-r', '--label-left', '--label-right', '--label-bottom'];
  const DEFAULT_ROW = {step: 280, view: 1728, w: 256, lead: 2};
  let worn = null, row = DEFAULT_ROW;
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
  // The row's box, track and label for a layout, as CSS values. The track
  // starts `pad` into the box and shows `view` pixels of tiles; the label
  // over the row lines up with the track.
  function place(root, l) {
    const [w, h, gap] = SHAPE[l.shape] || SHAPE.wide, step = w + gap;
    const full = l.x !== 'left' && l.x !== 'center' && l.x !== 'right';
    const view = full ? 1728 : Math.round(4.2 * step - gap);
    const pad = full || l.x === 'left' ? 96 : 48;
    const left = full || l.x === 'left' ? 0 : l.x === 'center' ? Math.round((1920 - view) / 2 - 48) : 1920 - 96 - view - 48;
    const width = full ? 1920 : l.x === 'right' ? 1920 - left : pad + view + 48;
    const bottom = l.y === 'lifted' ? 246 : 56, box = h + 56;
    const set = {'--tile-w': w, '--tile-h': h, '--tile-gap': gap, '--row-left': left, '--row-width': width, '--row-pad': pad,
      '--row-view': view, '--row-bottom': bottom, '--row-box-h': box, '--fade-l': full ? 72 : 36, '--fade-r': full ? 154 : 36,
      '--label-left': left + pad, '--label-right': 1920 - (left + pad + view), '--label-bottom': bottom + box + 2};
    for (const [k, v] of Object.entries(set)) root.style.setProperty(k, v + 'px');
    root.dataset.row = l.shape in SHAPE ? l.shape : 'wide';
    root.dataset.rowAt = (full ? 'full' : l.x) + ' ' + (l.y === 'lifted' ? 'lifted' : 'bottom');
    row = {step, view, w, lead: full ? 2 : 1};
  }
  function unplace(root) {
    for (const v of ROW_VARS) root.style.removeProperty(v);
    delete root.dataset.row; delete root.dataset.rowAt;
    row = DEFAULT_ROW;
  }
  function wear(root, scene) {
    const k = (window.JARVIS_SKINS || {})[scene] || null;
    const key = k ? scene : null;
    if (key === worn && root.dataset.skinFor === (key || '')) return k;
    worn = key;
    for (const v of VARS) root.style.removeProperty(v);
    unplace(root);
    if (!k) { delete root.dataset.skin; delete root.dataset.skinFor; return null; }
    root.style.setProperty('--sk-bg', k.bg);
    root.style.setProperty('--sk-ink', k.ink);
    root.style.setProperty('--sk-acc', k.acc);
    if (Array.isArray(k.ink2)) k.ink2.forEach(([b, c], i) => { root.style.setProperty('--sk-b' + i, b); root.style.setProperty('--sk-k' + i, c); });
    else if (k.ink2) root.style.setProperty('--sk-ink2', k.ink2);
    if (k.l) place(root, k.l);
    root.dataset.skin = k.s;
    root.dataset.skinFor = scene;
    return k;
  }
  window.JarvisSkins = {dress, wear, row: () => row};
})();
