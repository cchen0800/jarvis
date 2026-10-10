// The phone page of Smiski Island. It draws what the server says
// (island.view in homectl/island.py) and decides nothing: which buttons show
// is the view's `can`, and every word comes from the view.
(() => {
  const $ = id => document.getElementById(id);
  const TOKEN = document.body.dataset.token || '';
  // The island itself, at its own address only: there the login opens it. In
  // the house the page that carries the token is the way in.
  if (location.hostname.startsWith('island.')) document.getElementById('to-island').hidden = false;
  // The phone check plays as a test player on a test clock. The server drops
  // both anywhere but the dev profile on this machine.
  const here = new URLSearchParams(location.search);
  const pass = ['as', 'at'].filter(k => here.get(k)).map(k => `${k}=${encodeURIComponent(here.get(k))}`).join('&');
  const url = path => pass ? `${path}?${pass}` : path;

  const TITLES = {news: 'In the night', moment: 'Today', out: 'Out', evening: 'How it went',
                  coax: 'Hiding', care: 'A quiet day', asleep: 'Asleep'};
  const LABELS = {read: 'Read', sleep: 'Sleep', snack: 'Snack', pat: 'Pat'};
  const EVENTS = {picnic: 'Picnic', film: 'Film', fishing: 'Fishing'};
  const NEEDS = [['rest', 'Rest'], ['food', 'Food'], ['fun', 'Fun'], ['friends', 'Friends']];
  const MOODS = ['Sad', 'Low', 'Okay', 'Happy', 'Very happy'];   // mood -2 to 2 (MOOD_BANDS)
  // How it stands, by step, then by mood. A pose name from POSES in
  // design/village/smiski.js.
  const POSE = {asleep: 'sit', coax: 'hug', care: 'sit', out: 'walk', evening: 'chat'};
  const pose = (step, mood) => POSE[step] || (mood < 0 ? 'hug' : mood > 0 ? 'wave' : 'stand');

  function figure(v) {
    const args = [pose(v.step, v.smiski.mood), v.smiski.wear || []];
    if (window.drawSmiski) window.drawSmiski(...args);
    else window.smiskiWaiting = args;     // the module loads after this script
  }

  let house = null, card = null;

  async function call(path, body) {
    const headers = {};
    if (body) Object.assign(headers, {'Content-Type': 'application/json', 'X-Jarvis-Remote': '1'});
    if (TOKEN) headers.Authorization = 'Bearer ' + TOKEN;
    let r;
    try {
      r = await fetch(url(path), {method: body ? 'POST' : 'GET', credentials: 'same-origin', cache: 'no-store',
                                  headers, body: body ? JSON.stringify(body) : undefined});
    } catch {
      throw new Error('No connection. Try again.');
    }
    let out = {};
    try { out = await r.json(); } catch { /* not JSON */ }
    if (!r.ok || !out.ok) throw new Error(out.error || 'Something went wrong. Try again.');
    return out;
  }

  function oops(e) {
    $('error').textContent = e ? e.message : '';
    $('error').hidden = !e;
  }

  // One action at a time: a second tap while the first is on its way does
  // nothing, so two fast taps on Snack feed once.
  let busy = false;
  async function act(body) {
    if (busy) return;
    busy = true;
    oops(null);
    try {
      const v = await call('/island/act', body);
      draw(v);
      if (FX[body.action]) fx(FX[body.action]);
      // Your evening answer: the sign the server named for it (F017).
      const heard = v.card && v.card.answer;
      if (body.action === 'answer' && heard && SIGN_FX[heard.sign]) fx(SIGN_FX[heard.sign]);
    } catch (e) { oops(e); }
    busy = false;
  }

  // What a tap shows once the server took it (T018): a heart for a pat, a
  // snack that is eaten. Drawing only: the server already said yes.
  const FX = {pat: ['heart', '♥'], snack: ['snack', '🍙']};
  const SIGN_FX = {heart: ['heart', '♥'], nod: ['heart nod', '✓'], note: ['heart note', '♪']};
  function fx([kind, mark]) {
    const box = $('me-box'), el = document.createElement('span');
    el.className = 'fx ' + kind;
    el.textContent = mark;
    el.setAttribute('aria-hidden', 'true');
    el.addEventListener('animationend', () => el.remove());
    box.append(el);
  }

  function button(text, cls, onClick) {
    const b = document.createElement('button');
    b.textContent = text;
    b.className = cls;
    b.addEventListener('click', onClick);
    return b;
  }

  function drawFirst(v) {
    $('first').hidden = false;
    $('today').hidden = true;
    const box = $('houses');
    box.replaceChildren(...v.houses.map(h => {
      const b = button(String(h), 'house', () => {
        house = h;
        box.querySelectorAll('.house').forEach(x => x.classList.toggle('on', x === b));
        ready();
      });
      b.setAttribute('aria-label', 'House ' + h);
      return b;
    }));
    if (!v.houses.includes(house)) house = null;
    ready();
  }

  function ready() {
    $('start').disabled = !($('name').value.trim() && house);
  }

  function drawToday(v) {
    const s = v.smiski;
    $('first').hidden = true;
    $('today').hidden = false;
    $('who').textContent = s.name;
    $('when').textContent = 'Day ' + v.day;
    $('step-name').textContent = `${s.step_name} · ${MOODS[Math.max(0, Math.min(4, s.mood + 2))]}`;
    $('needs').replaceChildren(...NEEDS.map(([k, label]) => {
      const n = document.createElement('span');
      n.innerHTML = `${label}<i><u style="width:${Math.max(0, Math.min(100, s.needs[k]))}%"></u></i>`;
      return n;
    }));
    // A new card slides in; the same card drawn again stays still.
    const said = v.card.kind + '|' + (v.card.text || '');
    if (card !== null && said !== card) {
      $('card').classList.remove('new');
      void $('card').offsetWidth;   // so the slide starts again
      $('card').classList.add('new');
    }
    card = said;
    $('card-title').textContent = TITLES[v.card.kind] || '';
    $('card-text').textContent = v.card.text || '';
    $('card-text').hidden = !v.card.text;
    // Who it met: the line both players read on the morning after they both came.
    $('card-meet').textContent = v.card.meet || '';
    $('card-meet').hidden = !v.card.meet;
    // Parcels: the gifts a friend sent, opened in the night.
    $('card-gifts').replaceChildren(...(v.card.gifts || []).map(line => {
      const li = document.createElement('li');
      li.textContent = line;
      return li;
    }));
    $('card-gifts').hidden = !(v.card.gifts || []).length;
    // Its own way: lines you picked, said back in its pep talk or its speech.
    $('card-own').replaceChildren(...(v.card.own || []).map(line => {
      const li = document.createElement('li');
      li.textContent = line;
      return li;
    }));
    $('card-own').hidden = !(v.card.own || []).length;
    // Your answer, and how your Smiski took it.
    const heard = v.card.answer;
    $('reply-you').textContent = heard && heard.you ? 'You: ' + heard.you : '';
    $('reply-you').hidden = !(heard && heard.you);
    $('reply-it').textContent = heard ? heard.reply : '';
    $('card-reply').hidden = !heard;
    $('picks').replaceChildren(...v.picks.map(p => {
      const key = p.tone || p.pick;
      const b = button('', 'pick ' + key, () => act(p.tone ? {action: 'pep', tone: p.tone} : {action: 'answer', pick: p.pick}));
      b.innerHTML = '<em></em><span></span>';
      b.querySelector('em').textContent = key[0].toUpperCase() + key.slice(1);
      b.querySelector('span').textContent = p.text || '';
      return b;
    }));
    $('later').textContent = v.later || '';
    $('later').hidden = !v.later;
    $('acts').replaceChildren(...v.can.filter(a => LABELS[a]).map(a => button(LABELS[a], 'act', () => act({action: a}))));
    // The weekend (M004): Sunday's line on the news, and on Friday and
    // Saturday three picks for Sunday. The chosen one is marked.
    $('card-weekend').textContent = v.card.weekend || '';
    $('card-weekend').hidden = !v.card.weekend;
    const vote = v.vote;
    $('vote').hidden = !vote;
    $('vote-picks').replaceChildren(...(vote ? vote.picks : []).map(e => {
      const b = button(EVENTS[e] || e, 'act' + (vote.mine === e ? ' on' : ''), () => act({action: 'vote', event: e}));
      b.setAttribute('aria-pressed', String(vote.mine === e));
      return b;
    }));
    figure(v);
  }

  // The Story tab: the weeks as a path, from GET /island/story. A week that
  // is done or under way lists its days; a later week is its name only.
  const LINES = [['pep', 'You'], ['turn', ''], ['evening', ''], ['answer', 'You']];

  function drawDay(d) {
    const li = document.createElement('li');
    li.className = 'day';
    const head = document.createElement('h4');
    head.textContent = 'Day ' + d.day;
    li.append(head, ...LINES.filter(([k]) => d[k]).map(([k, who]) => {
      const p = document.createElement('p');
      p.className = k;
      if (who) {
        const b = document.createElement('b');
        b.textContent = who;
        p.append(b, ' ');
      }
      p.append(k === 'evening' ? `“${d[k]}”` : d[k]);
      return p;
    }));
    return li;
  }

  function drawStory(v) {
    $('story-week').textContent = 'Week ' + v.week;
    $('story-empty').hidden = v.weeks.some(w => w.days.length);
    $('path').replaceChildren(...v.weeks.map(w => {
      const li = document.createElement('li');
      li.className = 'week ' + w.state;
      const title = document.createElement('div');
      title.className = 'wk';
      title.innerHTML = '<i></i><b></b>';
      title.querySelector('i').textContent = w.week;
      title.querySelector('b').textContent = w.name;
      if (!w.days.length) {
        li.append(title);
        return li;
      }
      const box = document.createElement('details');
      box.open = w.state === 'now';
      const sum = document.createElement('summary');
      sum.append(title);
      const days = document.createElement('ol');
      days.className = 'days';
      days.replaceChildren(...w.days.map(drawDay));
      box.append(sum, days);
      li.append(box);
      return li;
    }));
  }

  // The play-back (T068b): after the feast, the Story tab offers the 180
  // days again, from GET /island/playback. Each scene shows for its
  // `seconds`; a tap on the scene goes on, Close stops. The scenes, their
  // order and their time are the server's.
  const SCENES = {first: 'The first day', friend: 'A new friend', feast: 'A feast', speech: 'The speech'};
  let film = null;

  function drawReplay(v) {
    film = v.ready && v.scenes.length ? {scenes: v.scenes, at: 0, timer: 0} : null;
    $('replay').hidden = !film;
  }

  function scene(i) {
    clearTimeout(film.timer);
    if (i >= film.scenes.length) return closeFilm();
    film.at = i;
    const s = film.scenes[i];
    $('scene-title').textContent = SCENES[s.kind] || '';
    $('scene-day').textContent = 'Day ' + s.day;
    $('scene-text').textContent = s.text || '';
    $('scene-text').hidden = !s.text;
    $('scene-lines').replaceChildren(...(s.lines || []).map(line => {
      const li = document.createElement('li');
      li.textContent = line;
      return li;
    }));
    $('scene-lines').hidden = !(s.lines || []).length;
    $('film-bars').querySelectorAll('i').forEach((b, k) => {
      b.className = k < i ? 'done' : k === i ? 'now' : '';
      b.style.setProperty('--s', (s.seconds || 3) + 's');
    });
    $('scene').classList.remove('new');
    void $('scene').offsetWidth;   // so the slide starts again
    $('scene').classList.add('new');
    film.timer = setTimeout(() => scene(i + 1), (s.seconds || 3) * 1000);
  }

  function openFilm() {
    if (!film) return;
    $('film-bars').replaceChildren(...film.scenes.map(() => document.createElement('i')));
    $('film').hidden = false;
    $('story').hidden = $('tabs').hidden = true;   // the scene has the screen to itself
    scene(0);
  }

  function closeFilm() {
    if (film) clearTimeout(film.timer);
    if ($('film').hidden) return;
    $('film').hidden = true;
    $('tabs').hidden = false;
    $('story').hidden = tab !== 'story';
  }

  $('replay').addEventListener('click', openFilm);
  $('scene').addEventListener('click', () => film && scene(film.at + 1));
  $('film-close').addEventListener('click', closeFilm);

  // ------------------------------------------------------------ the closet
  // The things it collects (design/village/items.js, written for this page
  // as /island-items.js with one picture of each on /island-items.webp). A
  // roll costs shells and gives one. A tap on a thing it has puts it on, in
  // place of what was in that slot, or takes it off. The server decides all
  // of it: this draws `closet` of the view.
  const ITEMS = window.ISLAND_ITEMS || {items: [], rarities: [], slots: [], tile: 112, cols: 12};
  const SLOT_NAMES = {head: 'Hats', face: 'Faces', neck: 'Necks', top: 'Tops', back: 'Backs', hand: 'Hands', ride: 'Rides', shoes: 'Shoes', friend: 'Friends'};
  const RARE = ['common', 'uncommon', 'rare', 'epic', 'legendary'];
  const SHEET = [ITEMS.cols, Math.ceil(ITEMS.items.length / ITEMS.cols)];   // tiles across and down the sheet of pictures
  const picture = (el, n) => {
    for (const [k, v] of [['--cols', SHEET[0]], ['--rows', SHEET[1]], ['--col', n % ITEMS.cols], ['--row', Math.floor(n / ITEMS.cols)]]) el.style.setProperty(k, v);
  };
  let rolled = null, closetNow = null;   // the roll already shown; the closet last drawn
  function drawCloset(v) {
    const c = closetNow = v.closet;
    if (!c) return;
    const owned = new Set(c.owned), worn = new Set(c.wear);
    $('closet-count').textContent = `${c.owned.length} of ${c.of}`;
    $('shells').textContent = c.shells;
    $('roll').textContent = `Roll ${c.cost}`;
    $('roll').disabled = c.shells < c.cost;
    const box = $('items');
    box.replaceChildren();
    for (const slot of ITEMS.slots) {
      const all = ITEMS.items.map((it, n) => ({...it, n})).filter(it => it.slot === slot);
      if (!all.length) continue;
      const head = document.createElement('h3');
      head.textContent = SLOT_NAMES[slot] || slot;
      const have = document.createElement('span');
      have.textContent = `${all.filter(it => owned.has(it.id)).length} of ${all.length}`;
      head.append(have);
      const grid = document.createElement('div');
      grid.className = 'things';
      for (const it of all.sort((a, b) => a.rare - b.rare || a.n - b.n)) {
        const b = document.createElement('button'), has = owned.has(it.id);
        b.className = `thing ${RARE[it.rare]}${has ? '' : ' none'}${worn.has(it.id) ? ' on' : ''}`;
        b.disabled = !has;
        b.setAttribute('aria-label', has ? `${it.name}, ${ITEMS.rarities[it.rare]}${worn.has(it.id) ? ', on' : ''}` : 'Not found yet');
        b.setAttribute('aria-pressed', String(worn.has(it.id)));
        picture(b, it.n);
        if (has) b.addEventListener('click', () => act({action: 'wear', item: it.id}));
        grid.append(b);
      }
      box.append(head, grid);
    }
    // A new roll: show what came out, once.
    const last = c.last;
    if (rolled === null) rolled = last ? last.n : 0;
    else if (last && last.n !== rolled) { rolled = last.n; reveal(last, c); }
  }
  function reveal(last, c) {
    const n = ITEMS.items.findIndex(it => it.id === last.item), it = ITEMS.items[n];
    if (!it) return;
    $('prize').className = `prize ${RARE[it.rare]}`;
    $('reveal-rarity').textContent = ITEMS.rarities[it.rare];
    picture($('reveal-pic'), n);
    $('reveal-name').textContent = it.name;
    $('reveal-note').textContent = last.new ? 'New' : `You have it. ${last.back} shells back.`;
    $('reveal-wear').hidden = !last.new || c.wear.includes(it.id);
    $('reveal-wear').onclick = () => { closeReveal(); act({action: 'wear', item: it.id}); };
    $('reveal-again').hidden = c.shells < c.cost;
    $('reveal').hidden = false;
    // The card comes in again for each roll.
    $('prize').style.animation = 'none'; void $('prize').offsetWidth; $('prize').style.animation = '';
  }
  const closeReveal = () => { $('reveal').hidden = true; };
  $('roll').addEventListener('click', () => act({action: 'roll'}));
  $('reveal-again').addEventListener('click', () => { closeReveal(); act({action: 'roll'}); });
  $('reveal-done').addEventListener('click', closeReveal);

  // The Friends tab: the other players, from GET /island/friends. Gift opens
  // a row of the things you own; a tap on one sends it (M002).
  let giving = null, gaveNow = null;   // the friend whose row of things is open; today's gift
  const AGO = n => n === 0 ? 'Today' : n === 1 ? 'Yesterday' : `${n} days ago`;
  // The cap on hearts comes with the friends view (`hearts_max`): the rules hold it, not the page.
  const HEARTS = (n, max) => '♥'.repeat(n) + '♡'.repeat(Math.max(0, max - n));
  // How a friend's figure stands, from the word the rules give for what it does now.
  const FRIEND_POSE = {Asleep: 'sit', Hiding: 'hug', Resting: 'sit', Out: 'walk', Home: 'chat'};
  function friendPicture(f) {
    const img = document.createElement('img');
    img.className = 'fig';
    img.alt = '';
    const paint = () => { img.src = window.drawFriend(FRIEND_POSE[f.does] || 'stand', f.wear || []); };
    if (window.drawFriend) paint();
    else {
      const earlier = window.friendsWaiting;
      window.friendsWaiting = () => { if (earlier) earlier(); if (img.isConnected) paint(); };
    }
    return img;
  }
  function drawFriends(v) {
    const list = v.friends || [];
    $('friends-count').textContent = list.length ? String(list.length) : '';
    $('friends-empty').hidden = list.length > 0;
    $('friends-list').replaceChildren(...list.map(f => {
      const li = document.createElement('li');
      li.className = 'friend';
      li.append(friendPicture(f));
      const head = document.createElement('div');
      head.className = 'who';
      const name = document.createElement('b');
      name.textContent = f.name;
      const house = document.createElement('span');
      house.textContent = `House ${f.house}`;
      head.append(name, house);
      const line = document.createElement('div');
      line.className = 'about';
      line.textContent = `${f.step} · ${HEARTS(f.hearts, v.hearts_max)}`;
      const now = document.createElement('div');
      now.className = 'about now';
      now.textContent = `${f.does} · ${AGO(f.ago)}`;
      // F033: how its last day went, from the rules. Nothing before its first day.
      const last = document.createElement('div');
      last.className = 'about last';
      last.textContent = f.last || '';
      last.hidden = !f.last;
      const gave = gaveNow;
      const gift = button(gave ? (gave.to === f.id ? 'Sent' : 'Gift') : 'Gift', 'gift', () => {
        giving = giving === f.id ? null : f.id;
        drawFriends(v);
      });
      gift.disabled = !!gave || !(closetNow && closetNow.owned.length);
      const text = document.createElement('div');
      text.className = 'text';
      text.append(head, line, now, last);
      li.append(text, gift);
      if (giving === f.id && !gave) {
        const row = document.createElement('div');
        row.className = 'things give';
        for (const id of closetNow.owned) {
          const n = ITEMS.items.findIndex(it => it.id === id);
          if (n < 0) continue;
          const b = document.createElement('button');
          b.className = `thing ${RARE[ITEMS.items[n].rare]}`;
          b.setAttribute('aria-label', `Give ${ITEMS.items[n].name}`);
          picture(b, n);
          b.addEventListener('click', async () => {
            giving = null;
            await act({action: 'gift', to: f.id, item: id});
            show('friends');
          });
          row.append(b);
        }
        li.append(row);
      }
      return li;
    }));
    // The named ones your Smiski knows, under the players: name, hearts, one line.
    const named = v.named || [];
    $('named-top').hidden = named.length === 0;
    $('named-count').textContent = named.length ? String(named.length) : '';
    $('named-list').replaceChildren(...named.map(k => {
      const li = document.createElement('li');
      li.className = 'known';
      const head = document.createElement('div');
      head.className = 'who';
      const name = document.createElement('b');
      name.textContent = k.name;
      const hearts = document.createElement('span');
      hearts.textContent = HEARTS(k.hearts, v.hearts_max);
      head.append(name, hearts);
      const about = document.createElement('div');
      about.className = 'about';
      about.textContent = k.about;
      li.append(head, about);
      return li;
    }));
  }

  let tab = 'today';
  async function show(name) {
    tab = name;
    document.querySelectorAll('.tab[data-tab]').forEach(t => t.classList.toggle('on', t.dataset.tab === name));
    $('today').hidden = name !== 'today';
    $('story').hidden = name !== 'story';
    $('closet').hidden = name !== 'closet';
    $('friends').hidden = name !== 'friends';
    if (name === 'friends') {
      try { drawFriends(await call('/island/friends')); } catch (e) { oops(e); }
    }
    if (name !== 'closet') closeReveal();
    oops(null);
    if (name !== 'story') closeFilm();
    if (name === 'story') {
      try {
        const [story, back] = await Promise.all([call('/island/story'), call('/island/playback')]);
        drawStory(story);
        drawReplay(back);
      } catch (e) { oops(e); }
    }
  }
  document.querySelectorAll('.tab[data-tab]').forEach(t => t.addEventListener('click', () => show(t.dataset.tab)));

  function draw(v) {
    $('status').hidden = true;
    $('tabs').hidden = !v.smiski;
    gaveNow = v.gave || null;
    if (v.smiski) { drawToday(v); drawCloset(v); } else drawFirst(v);
    if (v.smiski && tab !== 'today') $('today').hidden = true;
  }

  $('name').addEventListener('input', ready);
  $('start').addEventListener('click', () => act({action: 'start', name: $('name').value.trim(), house}));

  // The page's states (T018b). "Loading" shows until the first view. If that
  // fails, the reason shows with Try again. No network shows "Offline" at
  // the top, and the view comes back fresh once the network does.
  function load() {
    $('status').classList.remove('bad');
    $('status-text').textContent = 'Loading';
    $('retry').hidden = true;
    return call('/island/state').then(draw, e => {
      if ($('status').hidden) return oops(e);
      $('status').classList.add('bad');
      $('status-text').textContent = e.message;
      $('retry').hidden = false;
    });
  }
  $('retry').addEventListener('click', load);
  const online = () => { $('offline').hidden = navigator.onLine; };
  addEventListener('offline', online);
  addEventListener('online', () => {
    online();
    oops(null);
    if (!$('film').hidden) return;   // a scene plays: it keeps the screen
    if ($('status').hidden && tab === 'story') show('story');
    else load();
  });
  online();
  load();
})();
