/*
  The words for the Future themes (2026-11-18). Chris: "Make 20 new themes
  tonight ... futuristic, modernistic ... Don't do any of those basic 3D".
  Each theme is one shader or canvas; this file sets the words flat on it in
  the rule for every new theme (2026-10-27): the time is the biggest thing,
  every word is in Geist, no boxes, For you is the theme's own, each thing
  once. The type is Pinwheel's (Under the sky's poster type), so the twenty
  read as one family with the Shapes.

  Load it after frame.js, then call it once:
    Future.words({layout: 'col', place: 'left:120px;top:120px',
                  ink: '#f2f1ec', soft: .72, glow: 'rgb(0 0 0 / .35)'})
  layout  col (title over the story, notes on the right), diag (title top
          left, notes bottom right) or band (one row along the top or foot)
  place   CSS for where the block stands on the 1920x1080 stage
  ink     the text colour; soft is the small lines' strength
  glow    a soft text shadow so words read over a busy picture, or '' for none
  Frame.face is told the clock's face, so the home clock wears it too.
*/
(function () {
  const css = `
.fr-top{display:none}.fr-shade{display:none}.fr-cards{display:none}
.sw{position:absolute;display:grid;color:var(--fu-ink);font-family:"Geist","Helvetica Neue",Arial,sans-serif;font-size:26px;line-height:1.26;font-weight:450;text-shadow:var(--fu-glow);font-variant-numeric:tabular-nums}
.sw b{font-weight:700}
.sw-soft{color:var(--fu-soft)}
.sw .fr-clock{font-family:inherit;font-size:188px;font-weight:700;letter-spacing:-.06em;line-height:.84;color:var(--fu-ink);margin-left:-10px;white-space:nowrap;text-shadow:var(--fu-glow);gap:0}
.sw .fr-ampm{font-family:inherit;font-size:32px;font-weight:700;letter-spacing:-.02em;text-transform:lowercase;color:var(--fu-ink);margin-left:14px}
.sw-say{font-size:64px;font-weight:700;letter-spacing:-.05em;line-height:1;margin-top:18px;white-space:nowrap}
.sw-story{width:500px;font-size:32px;line-height:1.24;font-weight:450;letter-spacing:-.01em;text-wrap:balance;display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden}
.sw-from{margin-top:24px}
.sw-rule{width:150px;border-top:2px solid var(--fu-ink)}
.sw-date{display:flex;align-items:center;gap:16px;white-space:nowrap}
.sw-date .n{font-size:44px;font-weight:700;letter-spacing:-.04em;line-height:.8}
.sw-note{display:flex;flex-direction:column;gap:24px}
.sw-hl{display:flex;gap:22px}
.sw-days{display:grid;grid-template-columns:repeat(5,76px)}
.sw-days b{display:block}
.sw-fy{position:relative;display:flex;flex-direction:column;gap:24px}
.sw-fy::before{content:"\\201C";position:absolute;left:-38px;top:-12px;font-size:64px;font-weight:700;line-height:1}
.sw-fy[hidden],.sw-song[hidden],.sw-days[hidden]{display:none}
.sw-song div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;padding:24px;margin:-24px}
.sw-a,.sw-b,.sw-c,.sw-d,.sw-e,.sw-f,.sw-g{display:flex;flex-direction:column}
.sw-col{grid-template-columns:560px 400px;grid-template-areas:'a c' 'b c'}
.sw-col .sw-a{grid-area:a}.sw-col .sw-b{grid-area:b;margin-top:56px}.sw-col .sw-c{grid-area:c;padding-top:14px}
.sw-col .sw-story{height:160px}.sw-col .sw-rule,.sw-col .sw-date{margin-top:40px}
.sw-col .sw-fy{margin-top:48px;max-width:400px}.sw-col .sw-song{margin-top:auto}
.sw-diag .sw-a,.sw-diag .sw-d{position:absolute}
.sw-diag .sw-a{left:0;top:0}.sw-diag .sw-d{right:0;bottom:0;width:440px}
.sw-diag .sw-date{margin-top:40px}.sw-diag .sw-note{margin-top:40px}
.sw-diag .sw-story{width:440px}.sw-diag .sw-fy{margin-top:48px}.sw-diag .sw-song{margin-top:48px}
.sw-band{grid-template-columns:660px 560px 1fr;grid-template-areas:'a b c' 'e f g';align-items:start;row-gap:48px}
.sw-band .sw-a{grid-area:a}.sw-band .sw-b{grid-area:b;padding-top:14px}.sw-band .sw-c{grid-area:c;padding-top:14px}
.sw-band .sw-e{grid-area:e}.sw-band .sw-f{grid-area:f}.sw-band .sw-g{grid-area:g}
.sw-band .sw-note{flex-direction:row;gap:40px}.sw-band .sw-hl{white-space:nowrap}.sw-band .sw-days{grid-template-columns:repeat(5,70px)}
`;

  function words(o = {}) {
    const layout = o.layout || 'col';
    const root = document.documentElement.style;
    root.setProperty('--fu-ink', o.ink || '#f2f1ec');
    root.setProperty('--fu-soft', mix(o.ink || '#f2f1ec', o.soft == null ? .72 : o.soft));
    root.setProperty('--fu-glow', o.glow == null ? '0 1px 22px rgb(0 0 0 / .35)' : (o.glow || 'none'));
    root.setProperty('--clock-font', '"Geist",ui-sans-serif,system-ui,sans-serif');
    root.setProperty('--ui-font', '"Geist",ui-sans-serif,system-ui,sans-serif');
    root.setProperty('--ink', o.ink || '#f2f1ec');
    const st = document.createElement('style');
    st.textContent = css;
    document.head.append(st);
    if (Frame.face) Frame.face({family: 'Geist', weight: 700, style: 'normal'});

    const el = Frame.el;
    const time = el('div', 'sw-time', Frame.overlay.querySelector('.fr-clock'));
    const say = el('div', 'sw-say'), story = el('div', 'sw-story'), from = el('div', 'sw-from sw-soft');
    const day = el('span', 'n'), month = el('span'), weekday = el('div', 'sw-soft');
    const date = el('div', 'sw-date', day, month), rule = el('div', 'sw-rule');
    const now = el('div'), days = el('div', 'sw-days'), note = el('div', 'sw-note', now, days);
    const fy = el('div', 'sw-fy'), song = el('div', 'sw-song');
    song.hidden = fy.hidden = true;
    const PART = {time, say, story, from, rule, date, note, fy, song};
    const GROUPS = {
      col: {a: 'time say', b: 'story from rule date', c: 'note fy song'},
      diag: {a: 'time say date note', d: 'story from fy song'},
      band: {a: 'time say', b: 'story from', c: 'fy', e: 'note', f: 'date', g: 'song'},
    }[layout];
    const box = el('div', 'sw sw-' + layout, ...Object.entries(GROUPS).map(([g, names]) =>
      el('div', 'sw-' + g, ...names.split(' ').map(n => PART[n]))));
    box.style.cssText = o.place || 'left:120px;top:120px';
    Frame.overlay.append(box);

    const lines = (...rows) => rows.filter(Boolean).map(r => el('div', '', r));
    // The weather's sentence stays on one line: a long sky is set smaller.
    const fitSay = () => {
      say.style.fontSize = '';
      const room = say.parentElement.clientWidth || 600;
      for (let px = 64; px > 36 && say.scrollWidth > room; px -= 4) say.style.fontSize = px + 'px';
    };
    Frame.onMinute(d => {
      day.textContent = d.getDate();
      weekday.textContent = '( ' + d.toLocaleDateString('en-US', {weekday: 'long'}).toLowerCase() + ' )';
      month.replaceChildren(el('div', '', d.toLocaleDateString('en-US', {month: 'long'}) + ", '" + String(d.getFullYear()).slice(2)), weekday);
    });
    Frame.onData((d, changed) => {
      if (changed.has('weather')) {
        const w = d.weather, num = Number.isFinite;
        say.textContent = w && num(w.temp) ? String(w.sky || '').toLowerCase() + ', ' + Math.round(w.temp) + '°.' : '';
        fitSay();
        const hl = el('div', 'sw-hl', ...[num(w && w.high) ? 'High ' + Math.round(w.high) + '°' : '',
          num(w && w.low) ? 'Low ' + Math.round(w.low) + '°' : ''].filter(Boolean).map(x => el('span', '', x)));
        now.replaceChildren(...(w ? [hl, ...(w.where ? [el('div', 'sw-soft', w.where)] : [])] : []));
        // The next five days: a day's name over its high. No forecast yet, no days.
        const next = w ? Frame.days(5) : [];
        days.hidden = !next.length;
        days.replaceChildren(...next.map(x => el('div', '', x.name.toLowerCase(), el('b', '', x.high + '°'))));
      }
      if (changed.has('music')) {
        const m = d.music;
        song.hidden = !(m && m.track);
        song.replaceChildren(...(song.hidden ? [] : [el('div', '', el('b', '', m.track)), el('div', 'sw-soft', m.artist || '')]));
      }
      if (changed.has('forYou')) {
        const list = (d.forYou || []).filter(x => x && x.title).slice(0, 3);
        fy.hidden = !list.length;
        fy.replaceChildren(...list.map(x => el('div', '', el('b', '', x.title), ...(x.body ? [el('div', 'sw-soft', x.body)] : []))));
      }
      if (changed.has('headline')) {
        const h = d.headline;
        story.textContent = h && h.title || '';
        from.replaceChildren(...(h && h.title ? lines(h.source, h.ago) : []));
        if (story.animate && !changed.has('weather'))
          story.animate([{opacity: 0}, {opacity: 1}], {duration: 700, easing: 'ease-out'});
      }
    });
    document.fonts.ready.then(fitSay);
    return box;
  }

  // The ink at strength a, as an rgb() with alpha.
  function mix(hex, a) {
    const n = parseInt(hex.replace('#', ''), 16);
    return `rgb(${n >> 16 & 255} ${n >> 8 & 255} ${n & 255} / ${a})`;
  }

  window.Future = {words};
})();
