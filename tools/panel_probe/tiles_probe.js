// Audit probe, not product code. Finds the title tiles on a streaming site's
// page with no site-specific rules, groups them into rows, and reports what a
// phone list or a TV focus ring would have to work with.
//
// Paste it into the page's console, or run it as a {"js": ...} step of
// panel_probe. Written 2026-10-03 for design/REMOTE-NAV.md, which has the
// numbers it gave on Netflix, Tubi, Prime Video, Apple TV and YouTube.
//
// Known misses: a tile with a CSS background and no <img> counts (Netflix's
// public page), but a row name is found only when the row has a real heading
// near it, and ads are not skipped.
(() => {
  const vw = innerWidth, vh = innerHeight;
  const clean = s => (s || '').replace(/\s+/g, ' ').trim();
  const all = [];
  const collect = (root, depth) => {
    for (const el of root.querySelectorAll('a[href], [role=link], [role=button], button, [tabindex="0"]')) all.push(el);
    if (depth > 5) return;
    for (const h of root.querySelectorAll('*')) if (h.shadowRoot) collect(h.shadowRoot, depth + 1);
  };
  collect(document, 0);
  const hasPicture = el => {
    if (el.querySelector('img, picture, video, canvas, yt-image')) return true;
    for (const n of [el, ...el.querySelectorAll('*')].slice(0, 40)) {
      const bg = getComputedStyle(n).backgroundImage;
      if (bg && bg !== 'none' && /url\(/.test(bg)) return true;
    }
    return false;
  };
  const picUrl = el => {
    const img = el.querySelector('img');
    if (img) return img.currentSrc || img.src || '';
    for (const n of [el, ...el.querySelectorAll('*')].slice(0, 40)) {
      const m = /url\(["']?([^"')]+)/.exec(getComputedStyle(n).backgroundImage || '');
      if (m) return m[1];
    }
    return '';
  };
  const seen = new Set(), tiles = [];
  let offscreenX = 0, belowFold = 0, noLabel = 0;
  for (const el of all) {
    let r; try { r = el.getBoundingClientRect(); } catch (e) { continue; }
    if (r.width < 90 || r.height < 50 || r.width > vw * 0.62 || r.height > vh * 0.95) continue;
    const st = getComputedStyle(el);
    if (st.visibility === 'hidden' || st.display === 'none' || +st.opacity < 0.05) continue;
    if (el.closest('nav, header, footer, [role=navigation], [role=banner]')) continue;
    if (!hasPicture(el)) continue;
    // One tile, not the link inside the link.
    let dup = false;
    for (const t of seen) if (t.contains(el) || el.contains(t)) { dup = true; break; }
    if (dup) continue;
    seen.add(el);
    const img = el.querySelector('img');
    const label = clean(el.getAttribute('aria-label')) || clean(img && img.alt) || clean(el.getAttribute('title')) || clean(el.innerText).slice(0, 80);
    if (!label) noLabel++;
    const on = r.bottom > 0 && r.top < vh && r.right > 0 && r.left < vw;
    if (!on) { if (r.top >= vh || r.bottom <= 0) belowFold++; else offscreenX++; }
    tiles.push({el, label: label.slice(0, 70), href: (el.getAttribute('href') || '').slice(0, 90), tag: el.tagName.toLowerCase(),
      x: Math.round(r.left), y: Math.round(r.top + scrollY), w: Math.round(r.width), h: Math.round(r.height), on, pic: picUrl(el).slice(0, 80)});
  }
  // Rows: tiles whose tops sit within half a tile of each other.
  tiles.sort((a, b) => a.y - b.y || a.x - b.x);
  const rows = [];
  for (const t of tiles) {
    const row = rows[rows.length - 1];
    if (row && Math.abs(row.y - t.y) < Math.max(24, t.h * 0.5)) row.tiles.push(t);
    else rows.push({y: t.y, tiles: [t]});
  }
  // A row's name: the nearest heading above its first tile, inside a shared ancestor.
  const headingFor = el => {
    let n = el;
    for (let i = 0; i < 9 && n && n !== document.body; i++, n = n.parentElement || (n.getRootNode() && n.getRootNode().host)) {
      const h = n.querySelector && n.querySelector('h1, h2, h3, h4, [class*="rowHeader"], [class*="row-header"], [class*="RowTitle"], [class*="title" i][role=heading], [role=heading]');
      if (h && !el.contains(h) && h.getBoundingClientRect().top <= el.getBoundingClientRect().top + 4) {
        const t = clean(h.innerText); if (t && t.length < 70) return t;
      }
    }
    return '';
  };
  const out = rows.map(r => {
    r.tiles.sort((a, b) => a.x - b.x);
    return {name: headingFor(r.tiles[0].el), y: r.y, n: r.tiles.length, onscreen: r.tiles.filter(t => t.on).length,
      size: r.tiles[0].w + 'x' + r.tiles[0].h, first: r.tiles.slice(0, 4).map(t => t.label || '(no name)'), href: r.tiles[0].href, tag: r.tiles[0].tag};
  });
  const ae = document.activeElement;
  return {url: location.href.slice(0, 100), title: document.title.slice(0, 60), view: vw + 'x' + vh, pageHeight: document.documentElement.scrollHeight,
    candidates: all.length, tiles: tiles.length, onscreen: tiles.filter(t => t.on).length, offscreenSideways: offscreenX, belowFold, noLabel,
    withPicUrl: tiles.filter(t => t.pic).length, rows: out.length, named: out.filter(r => r.name).length,
    active: ae ? ae.tagName + (ae.id ? '#' + ae.id : '') : null, videos: document.querySelectorAll('video').length,
    sample: out.slice(0, 14)};
})()
