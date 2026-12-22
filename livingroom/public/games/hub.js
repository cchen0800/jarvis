// The list of games. The game you are on plays itself across the whole
// screen, and the five names sit along the bottom. Left and right change the
// game, OK opens it.
import { W, H, DT, TAU, clamp, ease, lerp, rr, label, big, legend, sound, Particles, optionsOf, KEY_OF, mount } from './kit.js';

export default async function hub(ids, canvas = document.getElementById('stage')) {
  const g = canvas.getContext('2d');
  document.title = 'Games';
  // A game whose file is missing on this machine is left off the list.
  const games = (await Promise.all(ids.map(id => import(`./${id}.js`).then(m => m.default).catch(() => null)))).filter(Boolean);
  if (!games.length) return;
  let at = Math.max(0, games.findIndex(game => game.id === location.hash.slice(1)));
  let demo = null, shown = at, turned = -9, clock = 0, last = 0, acc = 0, leaving = -1, slide = at;
  const fx = new Particles(), w3 = mount(canvas);
  const view = { t: 0, dt: 0, fx, w3, events: [], demo: true, shake() {} };
  const seed = () => (Math.random() * 2 ** 31) | 0;
  const begin = () => {
    const game = games[at];
    demo = game.create({ ...optionsOf(game), seed: seed(), demo: true });
    fx.list = [];
    w3.fx.list = [];
    shown = at;
  };
  begin();

  addEventListener('keydown', e => {
    const key = KEY_OF[e.key];
    if (!key || leaving >= 0) return;
    e.preventDefault();
    if (key === 'left' || key === 'right') {
      at = (at + (key === 'left' ? -1 : 1) + games.length) % games.length;
      turned = clock;
      sound('move');
    } else if (key === 'ok') {
      sound('pick');
      leaving = clock;
      setTimeout(() => location.replace('/games/' + games[at].id), 260);
    }
  });

  function tick(real) {
    clock += real;
    view.t = clock;
    view.dt = real;
    // The new game's picture comes in halfway through the fade.
    if (shown !== at && clock - turned > 0.16) begin();
    const game = games[shown];
    acc = Math.min(acc + real, DT * 5);
    while (acc >= DT) {
      acc -= DT;
      const input = {};
      for (const key of game.bot?.(demo) || []) input[key] = true;
      game.step(demo, DT, input);
      if (demo.over && (demo.overFor = (demo.overFor || 0) + DT) > 3) begin();
    }
    fx.step(real);
    w3.fx.step(real);
    slide = lerp(slide, at, 1 - Math.exp(-real * 14));
  }
  function render() {
    const game = games[shown];
    view.events = demo.events;
    demo.events = [];
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.globalAlpha = 1;
    g.clearRect(0, 0, W, H);
    g.save();
    game.draw(g, demo, view);
    g.restore();
    w3.show(view.dt);
    // Dark at the left and the bottom, where the words are.
    const side = g.createLinearGradient(0, 0, W * 0.7, 0);
    side.addColorStop(0, 'rgba(5,7,16,.82)');
    side.addColorStop(1, 'rgba(5,7,16,0)');
    g.fillStyle = side;
    g.fillRect(0, 0, W, H);
    const floor = g.createLinearGradient(0, H * 0.45, 0, H);
    floor.addColorStop(0, 'rgba(5,7,16,0)');
    floor.addColorStop(1, 'rgba(5,7,16,.92)');
    g.fillStyle = floor;
    g.fillRect(0, 0, W, H);
    // The fade between two games, and the fade out to the one picked.
    const since = clock - turned, dip = since < 0.32 ? 1 - Math.abs(since - 0.16) / 0.16 : 0;
    const out = leaving >= 0 ? clamp((clock - leaving) / 0.24, 0, 1) : 0;
    if (dip > 0 || out > 0) {
      g.fillStyle = `rgba(5,7,16,${Math.max(dip, out)})`;
      g.fillRect(0, 0, W, H);
    }

    label(g, 'Games', 96, 96, 40, 'rgba(255,255,255,.72)', 'left', 600);
    const here = games[at], k = ease.out(clamp(since / 0.4, 0, 1));
    g.save();
    g.globalAlpha = (0.2 + 0.8 * k) * (1 - out);
    big(g, here.name.toUpperCase(), 90, 610 + (1 - k) * 24, 240, '#fff', 'left');
    if (here.tagline) label(g, here.tagline, 98, 756 + (1 - k) * 24, 44, 'rgba(255,255,255,.84)', 'left', 500);
    g.restore();

    // The five names. The one you are on is the white one.
    const wide = 300, gap = 22, total = games.length * wide + (games.length - 1) * gap, x0 = W / 2 - total / 2, y = 880;
    rr(g, x0 + slide * (wide + gap), y, wide, 92, 46);
    g.fillStyle = '#fff';
    g.fill();
    games.forEach((game, i) => {
      const x = x0 + i * (wide + gap), on = Math.abs(slide - i) < 0.5;
      if (!on) {
        rr(g, x, y, wide, 92, 46);
        g.fillStyle = 'rgba(255,255,255,.12)';
        g.fill();
      }
      label(g, game.name, x + wide / 2, y + 48, 40, on ? '#0a0c18' : 'rgba(255,255,255,.86)', 'center', 700);
    });
    legend(g, [['left right', 'Choose'], ['ok', 'Play']], H - 46);
  }
  function frame(now) {
    const real = clamp((now - last) / 1000, 0, 0.1);
    w3.pace(now - last);
    last = now;
    tick(real);
    render();
    if (canvas.className !== 'is-list') canvas.className = 'is-list';
    requestAnimationFrame(frame);
  }
  window.jarvisHub = { ready: true, games: games.map(game => game.id), get at() { return games[at].id; } };
  requestAnimationFrame(now => { last = now; requestAnimationFrame(frame); });
}
