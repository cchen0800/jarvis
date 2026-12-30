// X's videos as a feed, one at a time and full screen, like TikTok and Reels.
//
// Chris, 2026-12-29: "Do we have a build for Twitter videos much like reels
// and TikToks", then "Build it". X's website has no such page: its Down key
// only scrolls. So this runs inside x.com, on the list X already loaded (For
// you, or a search). It finds the next post with a video, scrolls it to the
// middle, and draws that post's own player over the whole screen. Everything
// else on the page is hidden, not removed, so X keeps working underneath and
// loads more posts as the list moves. Ads and GIFs are passed over.
//
// The bedroom only. server.py puts it in front of tvos/media.js, in the file
// the TV reads (`_media_script`), and it answers the same verbs with the same
// words. On any other site, on X's other pages and before X has shown a post
// (a sign-in page) it answers null, and media.js takes the press.
//
// The feed starts by itself on X's Home and on a search, once this script
// has run on the page once: homectl/autofull.py `wake` reads the page after
// it opens. Up and Down are the last and the next video, from the phone's
// card too. Escape puts X's own page back, and a play press the feed.
//
// Comments open the post's own page, where X keeps the replies, and closing
// them comes back to the same video. `like` and `save` press X's own Like
// and Bookmark on the post.
(function (verb, arg) {
  'use strict';
  var X = window.__jarvisX;
  if (!X) X = window.__jarvisX = build();
  return X.act(verb || 'status', arg || {});

  function build() {
    var root = document.documentElement;
    var LIST = /^\/(home|search)\/?$/;
    var on = false, busy = false, now = null, quiet = false, held = false;
    var list = '';                       // the page the feed runs on
    var shut = false;                    // closed by hand: it stays closed
    var away = false, talk = false;      // on another page of X; that page is the replies
    var playBy = 0, rate = 1;
    var here = function () { return location.pathname + location.search; };
    var past = [], place = -1;           // the videos shown, in order, and where he is
    var sound = {id: '', tries: 0}, asked = 0, waited = null, box = null, swipeAt = 0;

    var one = function (el, q) { return el ? el.querySelector(q) : null; };
    // Not innerText: that reads as empty while the page is hidden. X draws an
    // emoji as a picture whose alt text is the emoji.
    var words = function (el) {
      if (!el) return '';
      var out = '';
      (function read(n) {
        if (n.nodeType === 3) out += n.data;
        else if (n.nodeName === 'IMG') out += n.alt || '';
        else [].forEach.call(n.childNodes, read);
      })(el);
      return out.replace(/\s+/g, ' ').trim();
    };

    // ------------------------------------------------------------ the posts
    // The link around the time is the post's own address. A quoted post has a
    // time too, but no link around it.
    function idOf(post) {
      var t = one(post, 'a[href*="/status/"] time');
      var m = t && /\/status\/(\d+)/.exec(t.closest('a').getAttribute('href'));
      return m ? m[1] : '';
    }
    function isAd(post) {
      return [].some.call(post.querySelectorAll('span'), function (s) {
        return !s.children.length && /^(Ad|Promoted)$/.test(s.textContent.trim());
      });
    }
    function isGif(player) {
      var v = one(player, 'video');
      return Boolean(v && /tweet_video/.test((v.currentSrc || v.src || '') + (v.poster || '')));
    }
    function posts() {
      return [].map.call(document.querySelectorAll('article[data-testid="tweet"]'), function (post) {
        return {post: post, id: idOf(post), player: one(post, '[data-testid="videoPlayer"]'),
          top: post.getBoundingClientRect().top};
      }).filter(function (p) {
        return p.id && p.player && !isGif(p.player) && !isAd(p.post);
      }).sort(function (a, b) { return a.top - b.top; });
    }
    function find(id) { return posts().filter(function (p) { return p.id === id; })[0] || null; }

    // ----------------------------------------------------------- the screen
    function dress() {
      if (!document.getElementById('jx-style')) {
        var s = document.createElement('style');
        s.id = 'jx-style';
        s.textContent = [
          'html.jx{background:#000!important;overflow:hidden!important;scrollbar-width:none}',
          'html.jx body{visibility:hidden!important;background:#000!important}',
          'html.jx .jx-open{overflow:visible!important}',
          'html.jx .jx-on video{visibility:visible!important}',
          '#jx{position:fixed;inset:0;z-index:2147483647;pointer-events:none;visibility:visible;color:#fff;',
          'font-family:Geist,-apple-system,"Helvetica Neue",sans-serif;text-shadow:0 1px 12px rgba(0,0,0,.75)}',
          '#jx .cap{position:absolute;left:4vw;bottom:6vh;width:26vw;transition:opacity .22s ease,transform .22s ease}',
          '#jx.wide .shade{position:absolute;inset:auto 0 0 0;height:38vh;background:linear-gradient(transparent,rgba(0,0,0,.72))}',
          '#jx.wide .cap{width:58vw}',
          '#jx .who{font-size:2.6vh;font-weight:600}',
          '#jx .who span{font-weight:400;opacity:.65;margin-left:.5em}',
          '#jx .say{font-size:2.2vh;line-height:1.4;margin-top:.7vh;overflow:hidden;display:-webkit-box;',
          '-webkit-box-orient:vertical;-webkit-line-clamp:8}',
          '#jx.wide .say{-webkit-line-clamp:2}',
          '#jx .line{position:absolute;left:0;bottom:0;height:.5vh;width:100%;background:#fff;',
          'transform:scaleX(0);transform-origin:0 0;opacity:.85}',
          '#jx .word{position:absolute;inset:0;display:grid;place-items:center;font-size:3vh;font-weight:500;',
          'opacity:0;transition:opacity .2s ease}',
          '#jx.moving .cap{opacity:0;transform:translateY(1vh)}',
          '#jx.told .word{opacity:1}'
        ].join('');
        document.head.appendChild(s);
      }
      if (!box || !box.isConnected) {
        box = document.createElement('div');
        box.id = 'jx';
        ['shade', 'cap', 'line', 'word'].forEach(function (c) {
          var d = document.createElement('div'); d.className = c; box.appendChild(d);
        });
        ['who', 'say'].forEach(function (c) {
          var d = document.createElement('div'); d.className = c; one(box, '.cap').appendChild(d);
        });
        root.appendChild(box);
      }
      root.classList.add('jx');
    }
    function tell(text) {
      if (!box) return;
      if (text) one(box, '.word').textContent = text;
      box.classList.toggle('told', Boolean(text));
    }
    function caption(p) {
      var name = one(p.post, '[data-testid="User-Name"]');
      var handle = (words(name).match(/@\w+/) || [''])[0];
      var who = one(box, '.who');
      who.textContent = words(one(name, 'a')) || handle;
      var h = document.createElement('span'); h.textContent = handle; who.appendChild(h);
      one(box, '.say').textContent = words(one(p.post, '[data-testid="tweetText"]')).replace(/https?:\/\/\S+/g, '');
    }
    // The player keeps its place in X's list and is only drawn bigger. Its
    // parent has the size X gave it, so the sum never reads its own result.
    function fit() {
      if (!now) return;
      var r = now.player.parentElement.getBoundingClientRect();
      if (!r.width || !r.height) return;
      var k = Math.min(innerWidth / r.width, innerHeight / r.height);
      var x = (innerWidth - r.width * k) / 2 - r.left, y = (innerHeight - r.height * k) / 2 - r.top;
      var want = 'translate(' + x.toFixed(1) + 'px,' + y.toFixed(1) + 'px) scale(' + k.toFixed(4) + ')';
      if (now.player.style.transform !== want) {
        now.player.style.transformOrigin = '0 0';
        now.player.style.transform = want;
      }
      now.player.classList.add('jx-on');
      // X puts some tall videos in a wide box, so the picture's own shape says
      // whether the words have room beside it.
      var v = one(now.player, 'video'), shape = v && v.videoHeight ? v.videoWidth / v.videoHeight : r.width / r.height;
      box.classList.toggle('wide', Math.min(r.width * k, r.height * k * shape) > innerWidth * 0.62);
    }
    function undress() {
      if (now) { now.player.classList.remove('jx-on'); now.player.style.transform = ''; now.player.style.transformOrigin = ''; }
      [].forEach.call(document.querySelectorAll('.jx-open'), function (el) { el.classList.remove('jx-open'); });
    }
    function put(p) {
      var last = now && one(now.player, 'video');
      if (last && now.id !== p.id) last.pause();
      undress();
      var fresh = !now || now.id !== p.id, v = one(p.player, 'video');
      now = p; held = false; playBy = performance.now() + 3000;
      if (fresh && v && v.currentTime > 0.5) v.currentTime = 0;   // X plays what is near by itself
      for (var el = p.player.parentElement; el && el !== root; el = el.parentElement) el.classList.add('jx-open');
      p.player.scrollIntoView({block: 'center'});
      caption(p); fit();
      box.classList.remove('moving');
      tell('');
    }

    // ------------------------------------------------------------ the watch
    // X draws its list again as it likes, so ten times a second this puts the
    // video back on the screen, keeps it playing and turns its sound on.
    function tick() {
      if (!on) {
        if (!shut && LIST.test(location.pathname) && document.querySelector('article[data-testid="tweet"]')) start();
        return;
      }
      if (here() !== list) {
        // Another list (a search) is a feed of its own.
        if (LIST.test(location.pathname)) { stop(); return; }
        if (!away) leave();
        return;
      }
      if (away) { back(); return; }
      if (!now) return;
      if (!now.player.isConnected) {
        var again = !busy && find(now.id);
        if (again) put(again);
        return;
      }
      fit();
      var v = one(now.player, 'video');
      if (!v) return;
      if (v.duration) one(box, '.line').style.transform = 'scaleX(' + Math.min(1, v.currentTime / v.duration) + ')';
      if (waited === null && v.readyState > 2 && !v.paused && v.currentTime > 0) waited = Math.round(performance.now() - asked);
      if (held || busy) return;
      if (v.ended) { v.currentTime = 0; play(v); return; }
      // Only a video that has just come up is started. Later a pause is
      // somebody's: the TV going off, or a click on the picture.
      if (v.paused) { if (performance.now() < playBy) play(v); return; }
      if (v.playbackRate !== rate) v.playbackRate = rate;
      if (sound.id !== now.id) sound = {id: now.id, tries: 0};
      if (v.muted && !quiet && sound.tries < 3) {
        sound.tries++;
        v.muted = false;
        if (v.volume < 0.3) v.volume = 0.3;
      }
    }
    // A browser may refuse a video with sound before the first press. It
    // plays silently then, and the sound comes on with the next press.
    function play(v) {
      var p = v.play();
      if (p && p.catch) p.catch(function (e) {
        if (e && e.name === 'NotAllowedError') { v.muted = true; sound.tries = 3; v.play().catch(function () {}); }
      });
    }

    // ----------------------------------------------------------- moving
    var wait = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };
    // Looks for a post `pick` accepts, and rolls the list by `step` screens
    // until there is one. X fetches more posts as the list nears its end.
    async function hunt(pick, step, limit) {
      var end = performance.now() + limit;
      while (on && !away && performance.now() < end) {
        var p = posts().filter(pick)[0];
        if (p) return p;
        scrollBy(0, innerHeight * step);
        await wait(120);
      }
      return null;
    }
    async function move(way) {
      if (busy || !on || away) return;
      if (way < 0 && place <= 0) { tell('This is the first video'); setTimeout(function () { tell(''); }, 1200); return; }
      busy = true; asked = performance.now(); waited = null;
      box.classList.add('moving');
      var slow = setTimeout(function () { tell(way < 0 ? 'Going back' : 'Finding the next video'); }, 900);
      var known = past[place + way], p;
      if (known) {
        p = find(known.id);
        if (!p) { scrollTo(0, known.y); await wait(120); p = await hunt(function (q) { return q.id === known.id; }, way * 0.4, 5000); }
      } else {
        var seen = {}, from = now ? now.post.getBoundingClientRect().top : -1e9;
        past.forEach(function (h) { seen[h.id] = 1; });
        // Below the video on screen, or anywhere once the list has rolled.
        var y0 = scrollY;
        p = await hunt(function (q) { return !seen[q.id] && q.top > from - (scrollY - y0); }, 0.8, 12000);
        if (p) past.push({id: p.id, y: 0});
      }
      clearTimeout(slow);
      if (p && on && !away) {
        place += way;
        put(p);
        past[place].y = scrollY;
      } else if (on && !away) {
        box.classList.remove('moving');
        tell(way < 0 ? 'That video is no longer in the list' : 'No more videos here');
        setTimeout(function () { tell(''); }, 2500);
        if (now && now.player.isConnected) put(now);
      }
      busy = false;
      tick();
    }

    // ---------------------------------------------------------- the presses
    var KEYS = {ArrowDown: 'next', ArrowUp: 'previous', Enter: 'toggle', ' ': 'toggle', Escape: 'stop'};
    function key(e) {
      if (!on || away || !KEYS[e.key] || e.metaKey || e.ctrlKey || e.altKey) return;
      e.preventDefault(); e.stopImmediatePropagation();
      if (e.type === 'keydown' && !e.repeat) act(KEYS[e.key], {});
    }
    // One swipe on a trackpad is many wheel events, with a long tail.
    function wheel(e) {
      if (!on || away) return;
      e.preventDefault(); e.stopImmediatePropagation();
      var t = performance.now(), fresh = t - swipeAt > 260;
      if (Math.abs(e.deltaY) < 12 && fresh) return;
      swipeAt = t;
      if (fresh) act(e.deltaY > 0 ? 'next' : 'previous', {});
    }
    addEventListener('keydown', key, true);
    addEventListener('keyup', key, true);
    addEventListener('wheel', wheel, {capture: true, passive: false});

    function start() {
      on = true; shut = false; away = talk = false; list = here();
      now = null; past = []; place = -1; busy = false;
      dress(); move(1);
    }
    function stop() {
      on = false; away = talk = false; undress(); now = null;
      root.classList.remove('jx');
      if (box) { box.remove(); box = null; }
    }
    // X moved to another of its pages: that page is shown as X draws it.
    function leave() {
      away = true; undress(); root.classList.remove('jx');
      if (box) box.style.display = 'none';
    }
    // Back on the list. X puts its posts back a moment later, so the video
    // he was on is waited for, then looked for where it was.
    async function back() {
      away = talk = false; dress(); box.style.display = '';
      if (!now) { move(1); return; }
      busy = true;
      var id = now.id, y = past[place] ? past[place].y : 0, p = null;
      for (var i = 0; i < 15 && !p && on; i++) { p = find(id); if (!p) await wait(100); }
      if (!p && on) { scrollTo(0, y); p = await hunt(function (q) { return q.id === id; }, 0.4, 4000); }
      busy = false;
      if (p && on) put(p); else if (on) move(1);
    }

    function status() {
      var v = now && now.player.isConnected && one(now.player, 'video');
      var t = v ? v.currentTime : 0, d = v && isFinite(v.duration) ? v.duration : 0;
      return {ok: true, found: false, app: 'x', kind: 'video', feed: true,
        title: box ? words(one(box, '.who')) : '', url: location.origin + list,
        at: Math.round(t), length: Math.round(d), paused: v ? v.paused : true, muted: Boolean(v && v.muted),
        skip: null, next: true, captions: null, fullscreen: !away, comments: talk,
        liked: now ? Boolean(one(now.post, '[data-testid="unlike"]')) : null,
        saved: now ? Boolean(one(now.post, '[data-testid="removeBookmark"]')) : null,
        // For the checks: which post, how many so far, and how fast it began.
        post: now ? now.id : '', place: place + 1, seen: past.length, busy: busy, start_ms: waited};
    }
    function act(what, arg) {
      if (!on) {
        // Closed by hand: a play press on X's list brings the feed back.
        if (shut && (what === 'toggle' || what === 'play') && LIST.test(location.pathname)) {
          start();
          return {ok: true, verb: what, say: 'X videos'};
        }
        tick();
        if (!on) return null;
      }
      var done = function (say, want) {
        var out = {ok: true, verb: what, say: say};
        if (want) out.want = want;
        return out;
      };
      if (what === 'status') return status();
      if (what === 'stop') { stop(); shut = true; return done('X\u2019s own page'); }
      if (what === 'comments') {
        if (talk) { talk = false; history.back(); return {ok: true, verb: what, say: 'Comments closed', comments: false, want: {comments: false}}; }
        var link = now && one(now.post, 'a[href*="/status/"] time');
        if (away || busy || !link) return {ok: false, why: 'No video on screen'};
        var v0 = one(now.player, 'video');
        if (v0) v0.pause();
        talk = true; link.closest('a').click();
        return {ok: true, verb: what, say: 'Comments open', comments: true, want: {comments: true}};
      }
      if (what === 'comments_up' || what === 'comments_down') {
        if (!talk) return {ok: false, why: 'No comments are open'};
        scrollBy({top: innerHeight * 0.7 * (what === 'comments_up' ? -1 : 1), behavior: 'smooth'});
        return {ok: true, verb: what, say: '', comments: true};
      }
      // Any other page of X, opened by a click: its video is media.js's.
      if (away) return null;
      if (what === 'next' || what === 'previous') {
        if (busy) return {ok: false, why: 'Still moving'};
        sound.id = '';
        move(what === 'next' ? 1 : -1);
        return done(what === 'next' ? 'Next video' : 'Previous video');
      }
      if (what === 'fullscreen' || what === 'exit_fullscreen') return done('Already full screen');
      if (what === 'mute' || what === 'unmute') quiet = what === 'mute';
      if (what === 'speed') { rate = rate === 1 ? 2 : 1; }
      var v = now && one(now.player, 'video');
      if (!v) return {ok: false, why: 'No video on screen'};
      if (what === 'speed') { v.playbackRate = rate; return done(rate === 1 ? 'Normal speed' : '2x speed'); }
      if (what === 'toggle' || what === 'play' || what === 'pause') {
        held = what === 'pause' || (what === 'toggle' && !v.paused);
        if (held) v.pause(); else { playBy = performance.now() + 3000; play(v); }
        return done('', {paused: held});
      }
      if (what === 'mute' || what === 'unmute') {
        v.muted = quiet;
        if (!quiet && v.volume < 0.3) v.volume = 0.3;
        return done('', {muted: quiet});
      }
      if (what === 'back' || what === 'forward' || what === 'seek' || what === 'restart') {
        var step = Math.max(1, Math.min(600, Number(arg.seconds) || 10));
        var to = what === 'restart' ? 0 : what === 'seek' ? Number(arg.to) : v.currentTime + (what === 'back' ? -step : step);
        if (!isFinite(to)) return {ok: false, why: 'Say a time to jump to'};
        to = Math.max(0, Math.min(Math.max(0, (v.duration || to) - 0.5), to));
        v.currentTime = to;
        return done('', {at: to});
      }
      if (what === 'like' || what === 'save') {
        var liking = what === 'like';
        var off = one(now.post, liking ? '[data-testid="unlike"]' : '[data-testid="removeBookmark"]');
        var b = off || one(now.post, liking ? '[data-testid="like"]' : '[data-testid="bookmark"]');
        if (!b) return {ok: false, why: 'No ' + what + ' button on this post'};
        b.click();
        return liking ? done(off ? 'Like taken back' : 'Liked', {liked: !off})
          : done(off ? 'Taken out of your saves' : 'Saved', {saved: !off});
      }
      return null;
    }
    setInterval(tick, 100);
    return {act: act};
  }
})
