// The phone's video controls, run inside the page that is playing.
//
// One function for both TVs: the bedroom's panel runs it through
// BurseStage (tvos/bridge.js hands it to the app), the living room's Chrome
// through the P3's DevTools link (livingroom/browser.mjs). Each caller wraps
// it as `(<this file>)(verb, {seconds, to})` and reads back a plain object.
//
// Verbs:
//   status            what is playing: title, time, length, paused, what can be skipped.
//                     `found` is false on an app's menus (see watched, below).
//   play, pause, toggle
//   seek {to}         jump to a time, in seconds
//   back, forward {seconds}
//   next, previous    the next or the last video, episode or song. On YouTube Shorts the
//                     answer carries `key` ("down" or "up"): the room presses that real
//                     arrow key, which is how Shorts step.
//   skip              the intro, the recap or the ad, when the site offers to skip it
//   captions          captions on or off
//   fullscreen        the player's own full screen (a press while full screen does nothing)
//   exit_fullscreen   back out of it (a press while not full screen does nothing)
//                     On YouTube only a video that is on can go full screen. A press on its
//                     menus or on Shorts is refused in words, because it used to pin the whole
//                     page, which then could not scroll (the real YouTube, 2026-10-04).
//   like, shuffle     the music player's own heart and shuffle (Spotify, Apple Music)
//   list              the videos a YouTube page shows, for the phone's own list: the home
//                     feed, the "up next" list beside a video, or a page of results. They
//                     are the TV's own, so a signed-in TV gives its own picks.
//   comments          open the comments, or close them when they are open: YouTube (its
//                     side panel, beside the video), TikTok and Reels (their own button)
//   comments_up, comments_down
//                     scroll the open comments by most of their height. The phone's wheel
//                     and two-finger scroll land where the TV's pointer is, and that is
//                     usually over the video, not the comments (Chris, 2026-10-25: "I want
//                     to be able to scroll comments in YouTube, TikTok, whatever").
//   `status` says whether comments are open (`comments`), and which episode of
//   a show is on (`episode`: {show, season, number, name}, null for a film).
//
// TikTok and Instagram are feeds of short videos. `status` never finds a film
// there, so the phone keeps its arrows, which are the feed's own next and
// previous. A press (toggle, mute) acts on the clip in the middle of the screen.
// There `like`, `comments` and `save` press the site's own buttons on that
// clip, and `comments` pressed again closes them. `speed` plays the feed at
// 2x, and pressed again at 1x. A feed also plays with its sound on (see
// soundOn, below).
//
// Music is read off the player's own bar, not a video element: Spotify and
// Apple Music keep their audio out of the page. `kind` says which it is.
//
// A press answers with `want` when it knows what the page will say once it
// has landed ({paused: true}, {fullscreen: true}, {at: 92}, {comments: true}).
// The room reads the page until it says that, and answers the phone then,
// instead of waiting a flat beat for one read. On a feed the read also says
// whether the clip is saved (`saved`), for the Save press.
//
// It runs synchronously and never waits: WebKit's evaluateJavaScript does not
// wait for a promise. A button that only exists while the player's controls
// are showing answers {retry: true} after waking them, and the caller asks
// once more a moment later.
//
// Netflix stops with error M7375 when a page sets currentTime itself, so on
// Netflix every seek goes through the site's own player. YouTube pauses and
// plays through its own player too, and every other site takes the video
// element as it is.
(function (verb, arg) {
  'use strict';
  arg = arg || {};
  var host = location.hostname.replace(/^www\./, '');
  var app = /(^|\.)youtube\.com$/.test(host) ? 'youtube'
    : /(^|\.)netflix\.com$/.test(host) ? 'netflix'
    : /(^|\.)spotify\.com$/.test(host) ? 'spotify'
    : /(^|\.)music\.apple\.com$/.test(host) ? 'applemusic'
    : /(^|\.)tiktok\.com$/.test(host) ? 'tiktok'
    : /(^|\.)instagram\.com$/.test(host) ? 'instagram' : null;
  var music = app === 'spotify' || app === 'applemusic';
  var feed = app === 'tiktok' || app === 'instagram';
  var $ = function (q) { try { return document.querySelector(q); } catch (e) { return null; } };
  var shown = function (el) {
    if (!el) return false;
    var r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  };
  var text = function (el) { return el ? (el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim() : ''; };
  var label = function (el) { return el ? (el.getAttribute('aria-label') || el.getAttribute('title') || text(el)) : ''; };

  // The film, not the muted preview in the sidebar: a video that has loaded
  // something beats one that has not, and the biggest beats the rest. A feed
  // keeps the next clip loaded at the same size just off the screen, so
  // there the one that covers the most of the screen wins.
  function film() {
    var all = [].slice.call(document.querySelectorAll('video, audio'));
    var best = null, score = -1;
    all.forEach(function (m) {
      var r = m.getBoundingClientRect();
      var size = m.tagName !== 'VIDEO' ? 1 : feed ? 1 + share(m) * 1e6 : r.width * r.height;
      var s = (m.readyState > 0 ? 1e9 : 0) + size;
      if (s > score) { best = m; score = s; }
    });
    return best;
  }
  // Is a video on, or is the app showing its menus? Chris, 2026-10-02: the
  // remote shows the pointer until a video plays, and the playback buttons
  // only while one does. A paused video still counts, so Play is there.
  // YouTube and Netflix say it in the address: any page but their player is
  // a menu, even with a trailer or a small player going on it. On any other
  // site the film is a video that covers a quarter of the screen or more,
  // and runs four minutes or more, or is live with its sound on. A looping
  // clip, a trailer at the top of a menu and a muted live preview are not.
  // A feed is neither. A TikTok clip over four minutes passed the test, and
  // the phone swapped its arrows for playback buttons in the middle of a
  // scroll, then swapped back on the next short clip (2026-10-04).
  var PLAYER = {youtube: /^\/(watch|shorts\/|live\/|embed\/)/, netflix: /^\/watch\//};
  // YouTube's TV page keeps its place after the #.
  function place() { return /^#\//.test(location.hash) ? location.hash.slice(1) : location.pathname; }
  function shorts() { return app === 'youtube' && /^\/shorts(\/|$)/.test(place()); }
  function share(m) {
    var full = document.fullscreenElement || document.webkitFullscreenElement;
    if (full && (full === m || full.contains(m))) return 1;
    var r = m.getBoundingClientRect();
    var w = Math.max(0, Math.min(r.right, innerWidth) - Math.max(r.left, 0));
    var h = Math.max(0, Math.min(r.bottom, innerHeight) - Math.max(r.top, 0));
    return w * h / Math.max(1, innerWidth * innerHeight);
  }
  function watched() {
    if (feed) return null;
    if (PLAYER[app]) return PLAYER[app].test(place()) ? film() : null;
    var best = null, most = -1;
    [].slice.call(document.querySelectorAll('video, audio')).forEach(function (m) {
      var d = m.duration;
      if (!(m.readyState > 0) || m.loop || !(d === Infinity ? !m.muted : d >= 240)) return;
      var s = m.tagName === 'VIDEO' ? share(m) : 0;
      if (m.tagName === 'VIDEO' && s < 0.25) return;
      if (s > most) { best = m; most = s; }
    });
    return best;
  }
  // Netflix's own player, the one that may seek.
  function netflix() {
    if (app !== 'netflix') return null;
    try {
      var vp = window.netflix.appContext.state.playerApp.getAPI().videoPlayer;
      var ids = vp.getAllPlayerSessionIds() || [];
      var id = ids.filter(function (i) { return /^watch/.test(i); }).pop() || ids[ids.length - 1];
      return id ? vp.getVideoPlayerBySessionId(id) : null;
    } catch (e) { return null; }
  }
  // Netflix and YouTube hide their controls when the mouse rests. A move
  // over the player brings them back, for the next look.
  function wake(v) {
    var target = (v && v.parentElement) || document.body;
    var r = target.getBoundingClientRect();
    var x = r.left + r.width / 2, y = r.top + r.height / 2;
    ['pointermove', 'mousemove'].forEach(function (type) {
      try { target.dispatchEvent(new MouseEvent(type, {bubbles: true, clientX: x, clientY: y})); } catch (e) { /* old engine */ }
    });
  }
  function press(el) {
    if (!el) return false;
    el.click();
    return true;
  }
  var all = function (q) { try { return [].slice.call(document.querySelectorAll(q)); } catch (e) { return []; } };
  function fullEl() { return document.fullscreenElement || document.webkitFullscreenElement || null; }
  // YouTube's player on screen: the big one, or Shorts' own. Its menus keep
  // the big one in the page with no size, with all of its buttons.
  function ytPlayer() { return all('#movie_player, #shorts-player').filter(shown)[0] || null; }
  function ytFullButton() {
    var mp = ytPlayer();
    return mp && mp.querySelectorAll ? [].slice.call(mp.querySelectorAll('.ytp-fullscreen-button')).filter(shown)[0] || null : null;
  }
  // A press on YouTube's button pins the page at once, and the player fills
  // it a moment later. Pressed in a video's first half second, the player
  // never did: the page stayed pinned around a small video, and the next
  // press said "Already full screen" (bedroom, 2026-10-28; 3 in 3 in the
  // TV's engine, tools/panel_probe). So on YouTube a pinned page counts as
  // full screen only while a press is still landing.
  var FULL_LAND_MS = 1500;
  function ytStuck() {
    var mp = app === 'youtube' && ytPlayer();
    return !!(mp && fullEl() && !mp.classList.contains('ytp-fullscreen')
      && Date.now() - (window.__jarvisFullAt || 0) > FULL_LAND_MS);
  }
  function fullscreenNow() {
    var mp = app === 'youtube' && ytPlayer();
    if (mp && mp.classList.contains('ytp-fullscreen')) return true;
    var fe = fullEl();
    return !!(fe && fe.isConnected !== false) && !ytStuck();
  }
  // Press YouTube's button, then look again: a page left pinned around a
  // small player is let go and pressed once more, up to three times. The
  // press waits until YouTube has heard the page let go, or it fails too.
  function ytFull(tries) {
    if (window.__jarvisFullTimer) { clearTimeout(window.__jarvisFullTimer); window.__jarvisFullTimer = 0; }
    var mp = ytPlayer();
    if (mp && mp.classList.contains('ytp-fullscreen')) return;
    var b = ytFullButton();
    if (!b) return;
    if (ytStuck()) {
      unpin();
      window.__jarvisFullTimer = setTimeout(function () { window.__jarvisFullTimer = 0; ytFull(tries); }, 400);
      return;
    }
    window.__jarvisFullAt = Date.now();
    press(b);
    if (tries > 1) {
      window.__jarvisFullTimer = setTimeout(function () {
        window.__jarvisFullTimer = 0;
        var cur = ytPlayer();
        if (cur && !cur.classList.contains('ytp-fullscreen') && ytStuck()) ytFull(tries - 1);
      }, FULL_LAND_MS + 100);
    }
  }
  // YouTube's own player, the one that may pause. A pause of its video
  // element behind its back did not hold while a video was starting: two
  // presses in ten on the real site, the player started the video again and
  // it played on (2026-10-04). On Shorts, never fall back to the hidden
  // #movie_player left behind by a prior watch page.
  function youtube() {
    if (app !== 'youtube') return null;
    var mp = shorts() ? ($('#shorts-player') && shown($('#shorts-player')) ? $('#shorts-player') : null)
      : (ytPlayer() || $('#movie_player'));
    return mp && typeof mp.pauseVideo === 'function' && typeof mp.playVideo === 'function' ? mp : null;
  }
  function unpin() {
    try { (document.exitFullscreen || document.webkitExitFullscreen).call(document); } catch (e) { /* nothing was pinned */ }
  }

  // What the site offers to skip right now, with its own words.
  function skipButton() {
    var q = app === 'youtube'
      ? '.ytp-skip-ad-button, .ytp-ad-skip-button, .ytp-ad-skip-button-modern, .ytp-ad-skip-button-container button'
      : app === 'netflix'
        ? '[data-uia="player-skip-intro"], [data-uia="player-skip-recap"], [data-uia="player-skip-preplay"]'
        : null;
    if (q) return [].slice.call(document.querySelectorAll(q)).filter(shown)[0] || null;
    // Another site: a button that says only what it skips. Not a page's own
    // "Skip navigation" link, which YouTube and most sites carry.
    return [].slice.call(document.querySelectorAll('button, [role="button"]')).filter(function (b) {
      return shown(b) && /^skip( (the )?(intro|recap|ads?|credits|opening|outro))?$/i.test(text(b));
    })[0] || null;
  }
  // YouTube hides its Next button outside a playlist, but its own player
  // still goes to the video it would play next.
  function nextButton() {
    if (app === 'youtube') {
      var b = $('.ytp-next-button'), mp = $('#movie_player');
      if (b && b.getAttribute('aria-disabled') !== 'true' && shown(b)) return b;
      return mp && typeof mp.nextVideo === 'function' ? {click: function () { mp.nextVideo(); }} : null;
    }
    if (app === 'netflix') return $('[data-uia="next-episode-seamless-button"]') || $('[data-uia="control-next"]');
    return null;
  }

  // ------------------------------------------------------------------ music
  // Spotify and Apple Music draw a player bar with their own buttons. Spotify
  // names them with data-testid; Apple Music's sit inside web components, so
  // the search walks into open shadow roots, only under the player.
  var SPOTIFY = {
    toggle: '[data-testid="control-button-playpause"]', next: '[data-testid="control-button-skip-forward"]',
    previous: '[data-testid="control-button-skip-back"]', shuffle: '[data-testid="control-button-shuffle"]',
    like: '[data-testid="now-playing-widget"] button[aria-checked], [data-testid="now-playing-widget"] [data-testid="add-button"]'
  };
  var NAMED = {toggle: /^(play|pause)$/i, next: /^(next|skip forward|next track)$/i,
    previous: /^(previous|skip back|previous track)$/i, shuffle: /shuffle/i,
    like: /^(love|unlove|like|add to liked songs|remove from liked songs|favou?rite)$/i};
  function deepAll(root, out, depth) {
    if (!root || depth > 6) return out;
    var all = root.querySelectorAll('*');
    for (var i = 0; i < all.length; i++) {
      var n = all[i];
      if (n.tagName === 'BUTTON' || n.getAttribute('role') === 'button') out.push(n);
      if (n.shadowRoot) deepAll(n.shadowRoot, out, depth + 1);
    }
    return out;
  }
  function musicButton(what) {
    if (app === 'spotify') {
      var hit = [].slice.call(document.querySelectorAll(SPOTIFY[what] || 'x-none')).filter(shown)[0];
      if (hit) return hit;
    }
    var bar = $('amp-chrome-player') || $('[data-testid="now-playing-bar"]') || $('footer') || document;
    var list = deepAll(bar.shadowRoot ? bar.shadowRoot : bar, [], 0);
    if (bar.shadowRoot) list = list.concat(deepAll(bar, [], 0));
    return list.filter(function (b) { return NAMED[what] && NAMED[what].test(label(b).trim()); })[0] || null;
  }
  var clockText = function (t) {
    var m = /^(\d+):(\d\d)(?::(\d\d))?$/.exec(String(t || '').trim());
    if (!m) return 0;
    return m[3] ? (+m[1]) * 3600 + (+m[2]) * 60 + (+m[3]) : (+m[1]) * 60 + (+m[2]);
  };
  function musicRead() {
    var title = '', artist = '';
    try {
      var md = navigator.mediaSession && navigator.mediaSession.metadata;
      if (md) { title = md.title || ''; artist = md.artist || ''; }
    } catch (e) { /* no media session */ }
    if (!title && app === 'spotify') {
      title = text($('[data-testid="context-item-info-title"]')) || text($('[data-testid="context-item-link"]'));
      artist = artist || text($('[data-testid="context-item-info-artist"]'));
    }
    var playBtn = musicButton('toggle');
    var playLabel = label(playBtn);
    var paused = playBtn ? /^play$/i.test(playLabel.trim()) : true;
    var v = film();
    if (v && !playBtn) paused = v.paused;
    var at = clockText(text($('[data-testid="playback-position"]')));
    var length = clockText(text($('[data-testid="playback-duration"]')));
    if (v && v.duration && isFinite(v.duration)) { at = v.currentTime; length = v.duration; }
    var like = musicButton('like'), shuffle = musicButton('shuffle');
    var checked = function (b) {
      if (!b) return null;
      var c = b.getAttribute('aria-checked') || b.getAttribute('aria-pressed');
      return c === null ? null : c === 'true';
    };
    return {
      ok: true, found: !!(title || playBtn), app: app, kind: 'music',
      title: title, artist: artist,
      at: Math.max(0, Math.round(at || 0)), length: Math.max(0, Math.round(length || 0)),
      paused: !!paused, skip: null, next: !!musicButton('next'), previous: !!musicButton('previous'),
      captions: null, fullscreen: false, liked: checked(like), shuffle: checked(shuffle),
      canLike: !!like, canShuffle: !!shuffle
    };
  }
  if (music) {
    if (verb === 'status') return musicRead();
    var want = verb === 'play' || verb === 'pause' ? 'toggle' : verb;
    if (verb === 'back' || verb === 'forward' || verb === 'seek') {
      var m = film();
      if (!m || !isFinite(m.duration)) return {ok: false, why: 'Jump in the music app itself'};
      var now = m.currentTime;
      m.currentTime = verb === 'seek' ? Math.max(0, Number(arg.to) || 0)
        : Math.max(0, now + (verb === 'back' ? -1 : 1) * Math.max(1, Math.min(600, Number(arg.seconds) || 10)));
      // Night 2026-12-09: a jump named nothing to wait for, so the room
      // waited its flat 0.35 s beat. The read says the place once it lands.
      return {ok: true, verb: verb, say: '', want: {at: Math.round(m.currentTime)}};
    }
    if (!/^(toggle|next|previous|like|shuffle)$/.test(want)) return {ok: false, why: 'The music player has no ' + verb.replace('_', ' ') + ' button'};
    var before = musicRead();
    if ((verb === 'play' && !before.paused) || (verb === 'pause' && before.paused)) return {ok: true, verb: verb, say: ''};
    var b = musicButton(want);
    if (!b) return {ok: false, why: 'The music player has no ' + want + ' button showing'};
    press(b);
    var said = {next: 'Next song', previous: 'Previous song', toggle: '',
      like: before.liked ? 'Removed from your likes' : 'Liked',
      shuffle: before.shuffle ? 'Shuffle off' : 'Shuffle on'}[want];
    return {ok: true, verb: verb, say: said};
  }

  // ------------------------------------------------------------------- feed
  // TikTok's and Reels' own buttons, found the way ultra scroll finds them
  // (tvos/feed.js, which runs in ultra scroll's own pages): the one nearest
  // the middle of the screen. TikTok marks its buttons with data-e2e and
  // closes its comments with an "exit" button. Instagram labels its icons.
  // Checked on both real sites at the TV's width on 2026-10-11, signed out.
  // Reels' comments and Save for a signed in person are not proven.
  function nearest(q) {
    var mid = innerHeight / 2, best = null, gap = Infinity;
    all(q).forEach(function (el) {
      if (!shown(el)) return;
      var r = el.getBoundingClientRect(), d = Math.abs(r.top + r.height / 2 - mid);
      if (d < gap) { gap = d; best = el; }
    });
    return best;
  }
  // An icon sits inside the button that takes the press.
  function pressOwn(el) {
    return press(el && ((el.closest && el.closest('button, [role="button"], a')) || el));
  }
  function tiktokButton(name) {
    var mid = innerHeight / 2, q = '[data-e2e="' + name + '"]';
    var item = all('[data-e2e="recommend-list-item-container"]').filter(function (el) {
      var r = el.getBoundingClientRect();
      return r.top <= mid && r.bottom >= mid;
    })[0];
    var own = item ? [].slice.call(item.querySelectorAll(q)).filter(shown)[0] : null;
    return own || nearest(q);
  }
  function igIcon() {
    return nearest([].slice.call(arguments).map(function (l) { return 'svg[aria-label="' + l + '"]'; }).join(', '));
  }
  // The site's own Save button on the clip on screen, and whether that clip
  // is in his saves (null with no button). The feed's read carries it, so a
  // save press is answered once the page says it, not after a flat beat.
  function saveButton() {
    return app === 'tiktok' ? tiktokButton('favorite-icon') : igIcon('Save', 'Remove');
  }
  function savedNow() {
    var b = saveButton();
    if (!b) return null;
    return app === 'tiktok' ? /^remove/i.test(label(b)) || b.getAttribute('aria-pressed') === 'true' : label(b) === 'Remove';
  }
  function feedPress(what) {
    var b, was;
    if (what === 'like') {
      b = app === 'tiktok' ? tiktokButton('like-icon') : igIcon('Like', 'Unlike');
      if (!b) return {ok: false, why: 'No like button on screen'};
      was = app === 'tiktok' ? b.getAttribute('aria-pressed') === 'true' : label(b) === 'Unlike';
      pressOwn(b);
      return {ok: true, verb: what, say: was ? 'Like taken back' : 'Liked'};
    }
    if (what === 'save') {
      b = saveButton();
      if (!b) return {ok: false, why: 'No save button on screen'};
      was = savedNow();
      pressOwn(b);
      return {ok: true, verb: what, say: was ? 'Taken out of your saves' : 'Saved', want: {saved: !was}};
    }
    // Comments: the way out first, so a second press closes them.
    b = app === 'tiktok' ? all('aside button[aria-label="exit"]').filter(shown)[0]
      : nearest('[role="dialog"] svg[aria-label="Close"], svg[aria-label="Close"]');
    if (b) { pressOwn(b); return {ok: true, verb: what, say: 'Comments closed', comments: false, want: {comments: false}}; }
    b = app === 'tiktok' ? tiktokButton('comment-icon') : igIcon('Comment');
    if (!b) return {ok: false, why: 'No comments button on screen'};
    pressOwn(b);
    return {ok: true, verb: what, say: 'Comments open', comments: true, want: {comments: true}};
  }
  // Reels starts every clip with its sound off, and keeps it off until its
  // own speaker button is pressed (Chris, 2026-10-11: "the audio being muted
  // from the get go when I open up reels"). A feed on the TV is for
  // watching, so each time this script runs in one it makes sure a watch is
  // on the page. Once a second the watch turns the sound on for the clip on
  // screen, if it plays muted. On Instagram it presses the site's own
  // speaker button first: that turns the sound on for every clip after it
  // (the real site, 2026-10-11). A clip still muted a second later is
  // unmuted itself. A clip that goes quiet again after three tries is left
  // alone, and a "mute" from the room stops the watch until an "unmute".
  function soundOn() {
    var w = window.__jarvisSound, v = film();
    if (!w || w.quiet || !v || v.tagName !== 'VIDEO' || !v.muted || v.paused) return;
    if (w.clip !== v) { w.clip = v; w.tries = 0; }
    if (w.tries >= 3) return;
    w.tries++;
    var own = app === 'instagram' && w.tries === 1 ? igIcon('Audio is muted') : null;
    if (own) pressOwn(own);
    else { v.muted = false; if (!levelKnows(v)) v.volume = Math.max(v.volume || 0, 0.3); }
  }
  // A feed at 2x (Chris, 2026-10-12: "a button for speed control for 2x
  // speed on tik tok"). The speed is the video's own. TikTok puts each new
  // clip back to 1x as it starts (the real site, the same day), so the page
  // keeps the speed that was asked for and gives it to a clip the moment it
  // plays, and once a second to any it missed. Nothing is kept at 1x: the
  // site's own speed stands until 2x is asked for.
  function speedKeep() {
    var w = window.__jarvisSpeed;
    if (!w || w.rate === 1) return;
    all('video, audio').forEach(function (m) {
      if (m.playbackRate !== w.rate) { m.defaultPlaybackRate = w.rate; m.playbackRate = w.rate; }
    });
  }
  function speedPress() {
    var w = window.__jarvisSpeed;
    if (!w) {
      w = window.__jarvisSpeed = {rate: 1, timer: setInterval(speedKeep, 1000)};
      if (document.addEventListener) document.addEventListener('playing', speedKeep, true);
    }
    w.rate = w.rate === 1 ? 2 : 1;
    if (w.rate === 1) all('video, audio').forEach(function (m) { m.defaultPlaybackRate = 1; m.playbackRate = 1; });
    else speedKeep();
    return {ok: true, verb: 'speed', say: w.rate === 1 ? 'Normal speed' : '2x speed'};
  }
  // --------------------------------------------------------------- loudness
  // One TikTok is loud and the next is quiet (Chris, 2026-10-25: "the audio
  // can be higher in one TikTok and lower in another, so find a way to
  // normalize it"). TikTok measures each clip's loudness itself and sends
  // the number with the clip (volumeInfo.Loudness: -20.2, -12.4 and -8.2 for
  // the first three on 2026-10-25, a spread of 12 dB). Each clip plays at
  // the volume that brings it to LEVEL_DB: a loud clip is turned down, a
  // quiet one plays at full volume. A page cannot play a clip above full
  // volume, so a clip quieter than LEVEL_DB stays a little quieter.
  //
  // The numbers come from TikTok's own data: the data in the page, every
  // answer from its API once this runs, and, for a clip still unknown, that
  // clip's own page, read once. The next clip is already in the page while
  // one plays, so its number is usually here before it starts.
  //
  // Web Audio was tried first and does not work here: TikTok already sends
  // its first clip through a Web Audio chain of its own ("Media element is
  // already associated with an audio source node", WebKit), and the clips
  // after it play straight from the video.
  var LEVEL_DB = -18;
  var LEVEL_LOWEST = 0.05;
  function harvest(o, depth) {
    if (!o || typeof o !== 'object' || depth > 14) return;
    var w = window.__jarvisLevel;
    if (o.video && o.video.volumeInfo && typeof o.id === 'string') {
      var l = Number(o.video.volumeInfo.Loudness);
      if (isFinite(l) && l < 0) w.loud[o.id] = l;
    }
    for (var k in o) if (Object.prototype.hasOwnProperty.call(o, k)) harvest(o[k], depth + 1);
  }
  function harvestPage(html) {
    var m = /<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>([\s\S]*?)<\/script>/.exec(html || '');
    try { if (m) harvest(JSON.parse(m[1]), 0); } catch (e) { /* not the page we know */ }
  }
  // The clip a video holds: TikTok names the box around each player after it
  // (xgwrapper-0-7690286989635046669), and a clip's own page has it in the address.
  function clipOf(v) {
    var box = v.closest && v.closest('[id^="xgwrapper-"]');
    var id = box ? box.id.split('-').pop() : (/\/video\/(\d+)/.exec(location.pathname) || [])[1];
    return /^\d{6,}$/.test(id || '') ? id : null;
  }
  // The leveler sets this clip's volume itself; the unmute leaves it be.
  function levelKnows(v) {
    var w = window.__jarvisLevel, id = w && clipOf(v);
    return !!(id && w.loud[id] !== undefined);
  }
  function levelAsk(id) {
    var w = window.__jarvisLevel, now = Date.now();
    if (!w.seen[id]) w.seen[id] = now;
    // The API's answer may still be on its way: a moment first.
    if (w.asked[id] || w.flying || now - w.seen[id] < 1200 || !w.fetch) return;
    w.asked[id] = true;
    w.flying = true;
    w.fetch.call(window, '/@/video/' + id, {credentials: 'include'})
      .then(function (r) { return r.ok ? r.text() : ''; })
      .then(harvestPage, function () { /* left at the site's own volume */ })
      .then(function () { w.flying = false; }, function () { w.flying = false; });
  }
  function levelTick() {
    var w = window.__jarvisLevel;
    if (!w || !w.on) return;
    all('video, audio').forEach(function (v) {
      var id = clipOf(v);
      if (!id) return;
      var l = w.loud[id];
      if (l === undefined) { levelAsk(id); return; }
      var want = Math.max(LEVEL_LOWEST, Math.min(1, Math.pow(10, (LEVEL_DB - l) / 20)));
      if (Math.abs(v.volume - want) > 0.005) v.volume = want;
    });
  }
  function levelOn() {
    if (window.__jarvisLevel) return;
    var w = window.__jarvisLevel = {on: true, loud: {}, seen: {}, asked: {}, flying: false, fetch: window.fetch};
    var data = $('#__UNIVERSAL_DATA_FOR_REHYDRATION__');
    try { if (data) harvest(JSON.parse(data.textContent), 0); } catch (e) { /* not the data we know */ }
    // Every answer from TikTok's API from now on, read beside the site. Its
    // feed asks for more clips as it goes.
    var api = function (url) { return /\/api\//.test(String(url || '')); };
    if (typeof w.fetch === 'function') {
      window.fetch = function (input) {
        var got = w.fetch.apply(window, arguments);
        if (api(typeof input === 'string' ? input : input && input.url)) {
          got.then(function (r) { return r.clone().json(); }).then(function (j) { harvest(j, 0); }, function () {});
        }
        return got;
      };
    }
    var X = window.XMLHttpRequest && window.XMLHttpRequest.prototype;
    if (X) {
      var open = X.open, send = X.send;
      X.open = function (method, url) { this.__jarvisApi = api(url); return open.apply(this, arguments); };
      X.send = function () {
        if (this.__jarvisApi) this.addEventListener('load', function () {
          try {
            if (this.responseType === 'json') harvest(this.response, 0);
            else if (!this.responseType || this.responseType === 'text') harvest(JSON.parse(this.responseText), 0);
          } catch (e) { /* not JSON */ }
        });
        return send.apply(this, arguments);
      };
    }
    w.timer = setInterval(levelTick, 300);
    // A new clip gets its volume the moment it starts, and again if the site
    // sets its own over it. At most four times a second, so a site that puts
    // its own volume back each time cannot start a tug of war.
    if (!document.addEventListener) return;
    document.addEventListener('playing', levelTick, true);
    document.addEventListener('volumechange', function () {
      if (Date.now() - (w.fixed || 0) < 250) return;
      w.fixed = Date.now();
      setTimeout(levelTick, 0);
    }, true);
  }

  // --------------------------------------------------------------- comments
  // The box the comments scroll in: the first comment's nearest parent that
  // scrolls. Class names on these sites change with every release, and a
  // comment's own mark has held longer.
  function scroller(el) {
    for (var p = el && el.parentElement; p && p !== document.body && p !== document.documentElement; p = p.parentElement) {
      var y = getComputedStyle(p).overflowY;
      if ((y === 'auto' || y === 'scroll') && p.scrollHeight > p.clientHeight + 4) return p;
    }
    return null;
  }
  var YT_COMMENTS = 'ytd-engagement-panel-section-list-renderer[target-id="engagement-panel-comments-section"]';
  // YouTube's comments panel when it is open. On a video it sits beside the
  // player (seen at the TV's 1536 by 864 on 2026-10-25), on Shorts over the
  // clip's side.
  function ytCommentsPanel() {
    return all(YT_COMMENTS).filter(function (p) {
      return p.getAttribute('visibility') === 'ENGAGEMENT_PANEL_VISIBILITY_EXPANDED' && shown(p);
    })[0] || null;
  }
  function commentsOpen() {
    if (app === 'youtube') return !!ytCommentsPanel();
    if (app === 'tiktok') return !!(all('aside button[aria-label="exit"]').filter(shown)[0] || all('[data-e2e="comment-level-1"]').filter(shown)[0]);
    if (app === 'instagram') return !!all('[role="dialog"] svg[aria-label="Close"]').filter(shown)[0];
    return false;
  }
  function commentsBox() {
    var first;
    if (app === 'youtube') {
      var panel = ytCommentsPanel();
      if (!panel) return null;
      first = panel.querySelector('ytd-comment-thread-renderer, ytd-comment-view-model');
      return (first && scroller(first)) || panel.querySelector('#contents.ytd-item-section-renderer');
    }
    if (app === 'tiktok') first = all('[data-e2e="comment-level-1"]').filter(shown)[0];
    else if (app === 'instagram') {
      var d = all('[role="dialog"]').filter(shown)[0];
      first = d && [].slice.call(d.querySelectorAll('ul li, [role="button"] + div span')).filter(shown)[0];
    }
    return first ? scroller(first) : null;
  }
  function commentsScroll(way) {
    var box = commentsBox();
    if (!box) return {ok: false, why: commentsOpen() ? 'The comments are still loading' : 'No comments are open'};
    var step = Math.round(box.clientHeight * 0.7) * (way === 'up' ? -1 : 1);
    try { box.scrollBy({top: step, behavior: 'smooth'}); } catch (e) { box.scrollTop += step; }
    return {ok: true, verb: 'comments_' + way, say: '', comments: true};
  }
  // YouTube's comments open in its own side panel, beside the video, the way
  // its own Comments button opens them. A video in full screen leaves full
  // screen first, since the panel is under the player there, and goes back
  // to it when the comments close.
  function ytPanel(open) {
    var root = $('ytd-app');
    if (!root) return false;
    root.dispatchEvent(new CustomEvent('yt-action', {bubbles: true, composed: true, detail: {
      actionName: 'yt-change-engagement-panel-visibility-action',
      args: [{changeEngagementPanelVisibilityAction: {targetId: 'engagement-panel-comments-section',
        visibility: open ? 'ENGAGEMENT_PANEL_VISIBILITY_EXPANDED' : 'ENGAGEMENT_PANEL_VISIBILITY_HIDDEN'}}],
      optionalAction: false, returnValue: []}}));
    return true;
  }
  function ytComments() {
    if (shorts()) {
      var own = nearest('ytd-reel-video-renderer[is-active] #comments-button button, #comments-button button');
      if (!own) return {ok: false, why: 'No comments button on this Short'};
      var was = commentsOpen();
      pressOwn(own);
      return {ok: true, verb: 'comments', say: was ? 'Comments closed' : 'Comments open', comments: !was, want: {comments: !was}};
    }
    var panel = ytCommentsPanel();
    if (panel) {
      var close = panel.querySelector('#visibility-button button, #header button[aria-label="Close"]');
      if (!(close && press(close))) ytPanel(false);
      if (window.__jarvisCommentsFull) {
        window.__jarvisCommentsFull = false;
        var fb = ytFullButton();
        if (fb && !fullscreenNow()) press(fb);
      }
      return {ok: true, verb: 'comments', say: 'Comments closed', comments: false, want: {comments: false}};
    }
    if (!/^\/watch/.test(place())) return {ok: false, why: 'Open a video first'};
    if (!$(YT_COMMENTS)) return {ok: false, why: 'This video has no comments'};
    window.__jarvisCommentsFull = fullscreenNow();
    if (window.__jarvisCommentsFull || fullEl()) {
      var mp = ytPlayer(), b = ytFullButton();
      if (mp && mp.classList.contains('ytp-fullscreen') && b) press(b); else unpin();
    }
    ytPanel(true);
    // Out of full screen, YouTube lays the page out again and can drop a
    // panel asked for in the same moment (WebKit, 2026-10-25): asked again.
    setTimeout(function () { if (!ytCommentsPanel()) ytPanel(true); }, 500);
    setTimeout(function () { if (!ytCommentsPanel()) ytPanel(true); }, 1200);
    return {ok: true, verb: 'comments', say: 'Comments open', comments: true, want: {comments: true}};
  }
  if (verb === 'comments_up' || verb === 'comments_down') return commentsScroll(verb === 'comments_up' ? 'up' : 'down');
  if (verb === 'comments' && app === 'youtube') return ytComments();

  // ------------------------------------------------------------ YouTube's list
  // The videos the YouTube page on the TV shows, for the phone to show as a
  // list (Chris, 2026-10-25: "put the recommended videos on the screen when
  // I open the YouTube"). The TV's own page, so a TV signed in to YouTube
  // gives its own picks. Signed out, YouTube's home is empty ("Try searching
  // to get started"), and the phone shows something else there.
  // YouTube keeps the pages it left in the document, hidden, so only the
  // page on screen counts. A card is YouTube's "lockup" (2025 on), or one of
  // the older kinds of card.
  var CARDS = 'yt-lockup-view-model, ytd-rich-grid-media, ytd-compact-video-renderer, ytd-video-renderer, ytd-grid-video-renderer';
  function ytCard(card) {
    if (card.closest('ytd-ad-slot-renderer, ytd-in-feed-ad-layout-renderer, ytd-promoted-video-renderer, #movie_player')) return null;
    var a = card.querySelector('a[href*="/watch?v="], a[href^="/shorts/"]');
    var href = a ? a.getAttribute('href') : '';
    var id = (/[?&]v=([\w-]{11})/.exec(href) || /\/shorts\/([\w-]{11})/.exec(href) || [])[1];
    if (!id) return null;
    // Most of "up next" is mixes, playlists YouTube makes from one song
    // (12 of 20 beside a music video, 2026-10-25). A tap plays the list
    // from its first video, as YouTube's own does.
    var list = (/[?&]list=([\w-]{2,64})/.exec(href) || [])[1] || '';
    var h = card.querySelector('h3[title], #video-title, h3');
    var title = (h && (h.getAttribute('title') || text(h))) || label(a);
    var rows = [].slice.call(card.querySelectorAll('.ytContentMetadataViewModelMetadataRow, #metadata-line, ytd-channel-name'));
    var parts = rows.map(function (r) {
      var bits = [].slice.call(r.querySelectorAll('.ytContentMetadataViewModelMetadataText, span.inline-metadata-item'));
      return bits.length ? bits.map(text).filter(Boolean) : [text(r)];
    });
    var channel = '', views = '', age = '';
    if (card.tagName === 'YT-LOCKUP-VIEW-MODEL') {
      channel = (parts[0] || [])[0] || '';
      views = (parts[1] || [])[0] || '';
      age = (parts[1] || [])[1] || '';
    } else {
      channel = text(card.querySelector('ytd-channel-name #text, #channel-name #text'));
      var meta = [].slice.call(card.querySelectorAll('#metadata-line span')).map(text).filter(Boolean);
      views = meta[0] || ''; age = meta[1] || '';
    }
    // "1.1M" alone is a count of views; YouTube's own words say so beside it.
    if (/^[\d.,]+[KMB]?$/.test(views)) views += ' views';
    var badge = text(card.querySelector('badge-shape .ytBadgeShapeText, .yt-badge-shape__text, ytd-thumbnail-overlay-time-status-renderer #text, .badge-shape-wiz__text'));
    var live = /^live$/i.test(badge) || !!card.querySelector('[aria-label="LIVE"], .badge-style-type-live-now-alternate');
    return {id: id, title: title.slice(0, 200), channel: channel.slice(0, 80), views: views.slice(0, 40), age: age.slice(0, 40),
      length: /^\d+(:\d\d){1,2}$/.test(badge) ? badge : '', live: live, short: /^\/shorts\//.test(href),
      list: list, mix: /^RD/.test(list)};
  }
  // The TV's own picks while something else is on (Chris, 2026-12-16: "make
  // it so I can always go back home on YouTube in the app and see
  // recommended videos"). The page reads YouTube's home behind the video, as
  // the person signed in on this TV, so the video plays on. Measured on the
  // living room TV that day: 22 picks in 1.3 s. A pick opens as a new page,
  // so the picks are kept in the tab (sessionStorage) and not on window.
  // `list` answers at once with what is kept, and `home_wait` says a newer
  // list is on its way.
  var PICKS_KEY = 'jarvis-yt-picks', PICKS_S = 600;
  function picksKept() {
    try {
      var p = JSON.parse(sessionStorage.getItem(PICKS_KEY) || 'null');
      return p && Array.isArray(p.videos) ? p : null;
    } catch (e) { return null; }
  }
  function picksKeep(videos) {
    try { if (videos.length) sessionStorage.setItem(PICKS_KEY, JSON.stringify({at: Date.now(), videos: videos})); } catch (e) { /* full, or off */ }
  }
  // One card in the home page's own data. YouTube calls it a lockup. Mixes
  // and playlists are lockups of another type and are left out, and so are
  // Shorts, which have a type of their own.
  function ytLockup(r) {
    if (!r || r.contentType !== 'LOCKUP_CONTENT_TYPE_VIDEO' || !/^[\w-]{11}$/.test(r.contentId || '')) return null;
    var md = (r.metadata || {}).lockupMetadataViewModel || {};
    var rows = (((md.metadata || {}).contentMetadataViewModel || {}).metadataRows || []).map(function (row) {
      return (row.metadataParts || []).map(function (p) { return (p.text && p.text.content) || ''; }).filter(Boolean);
    }).filter(function (bits) { return bits.length; });
    var badge = '';
    (((r.contentImage || {}).thumbnailViewModel || {}).overlays || []).forEach(function (o) {
      ((o.thumbnailBottomOverlayViewModel || {}).badges || []).forEach(function (b) {
        badge = badge || (b.thumbnailBadgeViewModel || {}).text || '';
      });
    });
    var title = (md.title || {}).content || '';
    if (!title) return null;
    var views = (rows[1] || [])[0] || '';
    if (/^[\d.,]+[KMB]?$/.test(views)) views += ' views';
    return {id: r.contentId, title: title.slice(0, 200), channel: ((rows[0] || [])[0] || '').slice(0, 80),
      views: views.slice(0, 40), age: ((rows[1] || [])[1] || '').slice(0, 40),
      length: /^\d+(:\d\d){1,2}$/.test(badge) ? badge : '', live: /^live$/i.test(badge), short: false, list: '', mix: false};
  }
  function picksRead(html) {
    var m = /var ytInitialData = (\{[\s\S]*?\});<\/script>/.exec(html || ''), out = [], seen = {};
    if (!m) return out;
    var data;
    try { data = JSON.parse(m[1]); } catch (e) { return out; }
    (function walk(o, depth) {
      if (!o || typeof o !== 'object' || depth > 40 || out.length >= 40) return;
      for (var k in o) {
        if (!Object.prototype.hasOwnProperty.call(o, k) || k === 'adSlotRenderer') continue;
        if (k === 'lockupViewModel') {
          var v = ytLockup(o[k]);
          if (v && !seen[v.id]) { seen[v.id] = 1; out.push(v); }
        } else walk(o[k], depth + 1);
      }
    })(data, 0);
    return out;
  }
  function picksAsk() {
    var w = window.__jarvisPicks || (window.__jarvisPicks = {flying: false, tried: 0});
    if (w.flying) return true;
    // A read that found nothing is not repeated on every ask.
    if (Date.now() - w.tried < 60000 || typeof window.fetch !== 'function') return false;
    w.flying = true; w.tried = Date.now();
    window.fetch('/', {credentials: 'include'})
      .then(function (r) { return r.ok ? r.text() : ''; })
      .then(function (html) { picksKeep(picksRead(html)); })
      .then(function () { w.flying = false; }, function () { w.flying = false; });
    return true;
  }
  function ytList() {
    var where = place();
    var page = /^\/watch/.test(where) ? 'watch' : /^\/shorts/.test(where) ? 'shorts'
      : /^\/results/.test(where) ? 'results' : where === '/' || where === '' ? 'home' : 'other';
    var open = all('ytd-page-manager > *').filter(function (p) { return !p.hasAttribute('hidden'); })[0] || document;
    var root = page === 'watch' ? (open.querySelector('#related') || open) : open;
    var out = [], seen = {};
    [].slice.call(root.querySelectorAll(CARDS)).some(function (card) {
      if (card.parentElement && card.parentElement.closest(CARDS)) return false;
      var v = ytCard(card);
      if (v && !seen[v.id]) { seen[v.id] = 1; out.push(v); }
      return out.length >= 40;
    });
    // The account button is there only when someone is signed in.
    var signed = !!$('#avatar-btn, ytd-topbar-menu-button-renderer img#img');
    var playing = /[?&]v=([\w-]{11})/.exec(location.search) || /^\/shorts\/([\w-]{11})/.exec(where);
    var answer = {ok: true, verb: 'list', page: page, signed: signed, playing: playing ? playing[1] : '', videos: out};
    if (page === 'home') { picksKeep(out); return answer; }
    var kept = picksKept();
    answer.home = kept ? kept.videos : [];
    answer.home_wait = (!kept || Date.now() - kept.at > PICKS_S * 1000) && picksAsk();
    return answer;
  }
  if (verb === 'list') return app === 'youtube' ? ytList() : {ok: false, why: 'Only YouTube has a list of videos here'};

  if (feed) {
    if (!window.__jarvisSound) window.__jarvisSound = {quiet: false, clip: null, tries: 0, timer: setInterval(soundOn, 1000)};
    if (app === 'tiktok') levelOn();
    if (verb !== 'mute') soundOn();
    if (verb === 'like' || verb === 'comments' || verb === 'save') return feedPress(verb);
    if (verb === 'speed') return speedPress();
  }

  // ------------------------------------------------------------------ video
  // YouTube marks its player while an ad plays. The video element is then
  // the ad, and the media session's title is the ad's file name
  // ("01_200826_v_w_05_cy_tcF_topMix..."), so the page's own title is read.
  function adOn() {
    var mp = app === 'youtube' && $('#movie_player');
    return !!(mp && mp.classList && mp.classList.contains('ad-showing'));
  }
  function title(v) {
    var t = '';
    if (adOn()) return text($('h1.ytd-watch-metadata')) || text($('#title h1')) || (document.title || '').replace(/\s*-\s*YouTube\s*$/i, '');
    try {
      var m = navigator.mediaSession && navigator.mediaSession.metadata;
      if (m && m.title) t = m.title + (m.artist ? ' · ' + m.artist : '');
    } catch (e) { /* no media session */ }
    if (!t && app === 'youtube') t = text($('h1.ytd-watch-metadata')) || text($('#title h1'));
    if (!t && app === 'netflix') {
      var box = $('[data-uia="video-title"]');
      if (box) {
        var parts = [].slice.call(box.children).map(text).filter(Boolean);
        t = parts.join(' · ') || text(box);
      }
    }
    // Netflix draws its title only while the controls show, so the last one
    // seen stands in until the page changes. YouTube watch pages share
    // /watch, so key on search params too to avoid leaking the prior video.
    var key = location.pathname + (app === 'youtube' ? location.search : '');
    if (t) window.__jarvisTitle = {key: key, t: t};
    else if (window.__jarvisTitle && window.__jarvisTitle.key === key) t = window.__jarvisTitle.t;
    if (!t) t = (document.title || '').replace(/^\(\d+\)\s*/, '').replace(/\s*[-|·]\s*(YouTube|Netflix)\s*$/i, '').trim();
    return t.replace(/^\(\d+\)\s*/, '')
      .replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
  }

  // ---------------------------------------------------------------- episode
  // Which episode is on: {show, season, number, name}, or null for a film.
  // Chris, 2026-12-21: "for any app playing episodes like Netflix, HBO Max,
  // can you display metadata about the actual episode number". The media
  // session names the show only (HBO), the episode only (Apple TV) or the
  // page ("Hulu | Watch"), so each site is asked where it keeps the rest.
  // Netflix and HBO Max have it as data, which the page fetches from its own
  // site once an episode. The others write it over the video, and most take
  // the words away with the controls, so the last ones read stand in until
  // the video changes. Where each site keeps it is from the PreMiD project's
  // notes (github.com/PreMiD/Activities), read 2026-12-21, and Peacock's from
  // the real page. A site can rename its boxes: then wordsAnywhere looks.
  var EPISODE = /\bS(?:eason)?\s*(\d{1,3})[\s:,.·•|\-–]*E(?:pisode|p)?\.?\s*(\d{1,4})\b/i;
  var LONE = /(?:^|·\s*)E(?:pisode|p)?\.?\s*(\d{1,4})\b/i;     // Netflix: "Show · E1 · Name"
  // Words that end up beside an episode line and are not its name.
  var NOT_NAME = /^(\d+:\d\d|\d+\s*(m|min|h|hr)\b|tv-?(ma|pg|14|g|y7?)\b|episodes?$|next|up next|cc$|hd$|4k$|audio|subtitles|back$|exit|close)/i;
  function episodeIn(line, lone) {
    line = String(line || '').replace(/[\u200e\u200f\u2066-\u2069]/g, '').replace(/\s+/g, ' ');
    var m = EPISODE.exec(line), one = !m && lone ? LONE.exec(line) : null, hit = m || one;
    // "Next episode: S1 E3" is about another one.
    if (!hit || /\b(up next|next episode|next up)\b/i.test(line.slice(0, hit.index))) return null;
    var name = line.slice(hit.index + hit[0].length).replace(/^[\s:,.·•|\-–"“]+/, '').split(/\s*[·•|]\s/)[0].replace(/["”\s]+$/, '');
    return {season: m ? +m[1] : null, number: m ? +m[2] : +one[1], name: NOT_NAME.test(name) ? '' : name.slice(0, 120)};
  }
  // Every piece of text under a node, in order, one " · " between them.
  function pieces(node) {
    var out = [];
    (function walk(n, depth) {
      if (!n || depth > 8 || out.length > 40) return;
      var kids = [].slice.call(n.children || []);
      if (!kids.length) { var t = text(n); if (t) out.push(t); return; }
      kids.forEach(function (k) { walk(k, depth + 1); });
    })(node, 0);
    return out.join(' · ');
  }
  // The show's name on the player, and the episode line near it. `line`
  // names the line's own box; without one it is looked for beside the name.
  var PLAYER_WORDS = {
    netflix: {show: '[data-uia="video-title"] h4', line: '[data-uia="video-title"]', lone: true},
    hbo: {show: '[data-testid="player-ux-asset-title"]'},
    hulu: {show: '.PlayerMetadata__titleText', line: '.PlayerMetadata__subTitle'},
    // Read off the real page on the bedroom TV, 2026-12-21: "S1 E8 Episode 8
    // TVMA". PreMiD's names for it were gone.
    peacock: {show: '[data-testid="pff-metadata-title"], [data-testid="metadata-title"]',
      line: '[data-testid="pff-additional-metadata"], [data-testid="metadata-description"]'},
    prime: {show: '.atvwebplayersdk-title-text', line: '.atvwebplayersdk-episode-info, .atvwebplayersdk-subtitle-text'},
    apple: {show: '.video-metadata .title', line: '.video-metadata .subtitle-text'},
    amc: {show: '.slot1', line: '.slot2', name: '.slot3'}
  };
  var SITES = [['netflix', /(^|\.)netflix\.com$/], ['hbo', /(^|\.)(hbomax|max)\.com$/], ['hulu', /(^|\.)hulu\.com$/],
    ['disney', /(^|\.)disneyplus\.com$/], ['peacock', /(^|\.)peacocktv\.com$/], ['prime', /(^|\.)(primevideo|amazon)\.com$/],
    ['apple', /(^|\.)tv\.apple\.com$/], ['amc', /(^|\.)amcplus\.com$/]];
  function first(q) { return [].slice.call(document.querySelectorAll(q)).filter(text)[0] || null; }
  function wordsOn(site) {
    if (site === 'disney') {
      try {
        var d = $('disney-web-player').mediaPlayer.mediaPlaybackCriteria.metadata, got = episodeIn(d.subtitle.text);
        if (got) got.show = d.title.text;
        return got;
      } catch (e) { return null; }
    }
    var q = PLAYER_WORDS[site];
    if (!q) return null;
    var show = first(q.show), line = q.line && first(q.line), found = line ? episodeIn(pieces(line), q.lone) : null;
    for (var up = show && show.parentElement, i = 0; !found && up && i < 3; up = up.parentElement, i++) found = episodeIn(pieces(up));
    if (!found) return null;
    if (!found.name && q.name) found.name = text(first(q.name));
    found.show = text(show);
    return found;
  }
  // A site that renamed its boxes, or one not listed: any label that calls
  // itself a title, an episode or metadata. A list of episodes has many, so
  // it counts only when every one of them names the same episode.
  function wordsAnywhere() {
    var all = document.querySelectorAll('[data-testid*="metadata" i], [data-testid*="title" i], [data-testid*="episode" i], ' +
      '[class*="metadata" i], [class*="subtitle" i], [class*="episode" i]');
    var found = null;
    for (var i = 0; i < all.length && i < 300; i++) {
      if ((all[i].textContent || '').length > 300) continue;
      var got = episodeIn(pieces(all[i]));
      if (!got) continue;
      if (found && (found.season !== got.season || found.number !== got.number)) return null;
      if (!found || (!found.name && got.name)) found = got;
    }
    if (found) found.show = '';
    return found;
  }
  // A page that describes its episode for search engines (Paramount+,
  // Crunchyroll). An app that changes pages without loading one can leave the
  // last page's words behind, so they must name this address or this title.
  function wordsForSearch() {
    var all = [].slice.call(document.querySelectorAll('script[type="application/ld+json"]'));
    for (var i = 0; i < all.length; i++) {
      try {
        var j = JSON.parse(all[i].textContent), n = Number(j.episodeNumber);
        if (!j.name || !(n > 0)) continue;
        var here = String(j.url || j['@id'] || '').indexOf(location.pathname) >= 0 || (document.title || '').indexOf(j.name) >= 0;
        if (here) return {show: (j.partOfSeries || {}).name || '', season: Number((j.partOfSeason || {}).seasonNumber) || null, number: n, name: String(j.name)};
      } catch (e) { /* not this one */ }
    }
    return null;
  }
  // The page's own names for what plays, when they carry "S1 E2".
  function wordsInTitles(md) {
    var lines = [md.title, md.artist, md.album, document.title];
    for (var i = 0; i < lines.length; i++) {
      var got = episodeIn(lines[i]);
      if (!got) continue;
      var line = String(lines[i]);
      got.show = line.slice(0, line.search(EPISODE)).replace(/[\s:,.·•|\-–(]+$/, '');
      return got;
    }
    return null;
  }
  var ASK = {
    netflix: {id: /^\/watch\/(\d+)/, url: function (id) { return '/nq/website/memberapi/release/metadata?movieid=' + id; },
      read: function (j, id) {
        var v = j.video, hit = null;
        if (!v || v.type !== 'show') return null;
        (v.seasons || []).forEach(function (s) {
          (s.episodes || []).forEach(function (e) {
            if (String(e.id || e.episodeId) === id) hit = {show: v.title, season: s.seq, number: e.seq, name: e.title};
          });
        });
        if (hit && v.hiddenEpisodeNumbers) hit.season = hit.number = null;
        return hit;
      }},
    hbo: {id: /^\/video\/watch\/([\w-]+)/,
      url: function () { return 'https://default.any-amer.prd.api.hbomax.com/cms/routes' + location.pathname + '?include=default'; },
      read: function (j, id) {
        var all = j.included || [], one = all.filter(function (x) { return (x.attributes || {}).alternateId === id && x.attributes.episodeNumber; })[0];
        if (!one || (one.attributes.videoType && one.attributes.videoType !== 'EPISODE')) return null;
        var ref = (((one.relationships || {}).show || {}).data || {}).id, show = all.filter(function (x) { return ref && x.id === ref; })[0];
        return {show: show ? show.attributes.name : '', season: one.attributes.seasonNumber, number: one.attributes.episodeNumber, name: one.attributes.name};
      }}
  };
  // Asked once an episode, and again a minute later if it failed, three
  // times in all. The answer is there for the next read, four seconds on.
  function asked(site) {
    var how = ASK[site], id = how && (how.id.exec(location.pathname) || [])[1];
    if (!id || typeof window.fetch !== 'function') return null;
    var w = window.__jarvisAsked;
    if (!w || w.id !== id) w = window.__jarvisAsked = {id: id, got: null, done: false, flying: false, tries: 0, at: 0};
    if (!w.done && !w.flying && w.tries < 3 && Date.now() - w.at > 60000) {
      w.flying = true; w.tries++; w.at = Date.now();
      window.fetch(how.url(id), {credentials: 'include'})
        .then(function (r) { if (!r.ok) throw new Error('refused'); return r.json(); })
        .then(function (j) { w.got = how.read(j, id); w.done = true; })
        .then(function () { w.flying = false; }, function () { w.flying = false; });
    }
    return w.got;
  }
  var plain = function (t) { return String(t || '').toLowerCase().replace(/[^a-z0-9]+/g, ''); };
  function episode(v) {
    if (!v || app === 'youtube' || music || feed || v.tagName === 'AUDIO') return null;
    try {
      var site = (SITES.filter(function (s) { return s[1].test(host); })[0] || [])[0], md = {};
      try { md = (navigator.mediaSession && navigator.mediaSession.metadata) || {}; } catch (e) { /* none */ }
      var data = asked(site);
      // HBO plays the next title a few seconds before its address changes:
      // the data is then about the one before.
      if (data && data.show && site === 'hbo' && md.title && plain(md.title) !== plain(data.show) && plain(md.title) !== plain(data.name)) data = null;
      // Prime keeps one address for a whole season; its video is a new one.
      var path = location.pathname, key = [path, md.title || '', site === 'prime' ? v.currentSrc : ''].join('|');
      var last = window.__jarvisEpisode, length = Math.round(v.duration) || 0;
      var got = data || wordsOn(site) || wordsForSearch() || wordsInTitles(md) || wordsAnywhere();
      if (!last || last.key !== key) {
        // The last episode's words can outlive it by a moment on the page of
        // the next one. The same words over a video of another length wait.
        last = window.__jarvisEpisode = {key: key, since: Date.now(), got: null, length: length,
          old: last && last.path !== path && last.got ? {is: JSON.stringify(last.got), length: last.length} : null, path: path};
      }
      if (got && !data && last.old && JSON.stringify(got) === last.old.is && Math.abs(length - last.old.length) > 2
        && Date.now() - last.since < 10000) got = null;
      if (got) { last.got = got; last.length = length; }
      return last.got;
    } catch (e) { return null; }     // never the reason a video button fails
  }

  function captionsState(v) {
    if (app === 'youtube') {
      var b = $('.ytp-subtitles-button');
      if (!b || b.style.display === 'none') return null;
      var on = b.getAttribute('aria-pressed') === 'true';
      // A video with no captions keeps the button, and a press on it does
      // nothing. The player's list of caption tracks decides: it is the
      // fact. The button's words are only asked when there is no list, since
      // they go stale (measured 2026-10-03: a video with two tracks whose
      // button still said "unavailable").
      var list = null;
      try { list = $('#movie_player').getOption('captions', 'tracklist'); } catch (e) { /* an older player */ }
      var none = Array.isArray(list) ? !list.length
        : /unavailable/i.test(b.getAttribute('data-title-no-tooltip') || b.getAttribute('data-tooltip-title') || '');
      return !on && none ? null : on;
    }
    var p = netflix();
    if (p) {
      try { var cur = p.getTextTrack(); return !!(cur && !cur.isNoneTrack && !/^off$/i.test(cur.displayName || '')); }
      catch (e) { return null; }
    }
    var tracks = v ? [].slice.call(v.textTracks || []).filter(function (t) { return /subtitles|captions/.test(t.kind); }) : [];
    if (!tracks.length) return null;
    return tracks.some(function (t) { return t.mode === 'showing'; });
  }

  function read(v) {
    var p = netflix();
    // A video that reached its end is not playing, though `paused` stays
    // false: the phone shows Play, and a press starts it again.
    var at = v ? v.currentTime : 0, length = v ? v.duration : 0, paused = v ? v.paused || v.ended : true;
    if (p) {
      try {
        at = p.getCurrentTime() / 1000;
        length = p.getDuration() / 1000;
        paused = p.isPaused();
      } catch (e) { /* the element's own numbers stand */ }
    }
    var skip = skipButton(), ad = adOn();
    var ytLive = false;
    if (app === 'youtube' && !ad) {
      var yp = ytPlayer();
      try { if (yp && typeof yp.getVideoData === 'function' && yp.getVideoData().isLive) ytLive = true; } catch (e) {}
      if (!ytLive) {
        var lb = $('.ytp-live-badge');
        if (lb && shown(lb) && (lb.disabled || lb.getAttribute('disabled') !== null)) ytLive = true;
      }
    }
    return {
      ok: true, found: !!v, app: app, kind: v && v.tagName === 'AUDIO' ? 'music' : 'video', title: title(v), episode: episode(v),
      // An ad, and its seconds left (the element is the ad while it plays).
      ad: ad, ad_left: ad && v && isFinite(v.duration) ? Math.max(0, Math.round(v.duration - v.currentTime)) : null,
      // The page's own address: autoplay and Next change the video and load
      // no page, so the room's last read of the address is often the video
      // before. A close saves this one (Remote._leaving).
      url: String(location.href).slice(0, 300),
      at: Math.max(0, Math.round(at || 0)),
      length: ytLive ? 0 : (isFinite(length) && length > 0 ? Math.round(length) : 0),
      paused: !!paused, muted: !!(v && v.muted),
      skip: skip ? (text(skip) || 'Skip') : null,
      next: !!(app === 'netflix' || shorts() || nextButton()),
      captions: captionsState(v),
      fullscreen: fullscreenNow(),
      comments: commentsOpen()
    };
  }

  // A press still finds a video on a menu (a voice "pause" stops a trailer),
  // but only a video that is on makes the phone show its buttons.
  if (verb === 'status') {
    var seen = watched();
    if (seen || !feed) return read(seen);
    // A feed: the clip on screen is read, so a "pause" can be answered with
    // what it did, but it is never a film to the phone.
    var row = read(film());
    row.found = false;
    row.saved = savedNow();
    return row;
  }
  var v = watched() || film();
  if (!v) return {ok: false, why: 'Nothing is playing on this page'};
  var p = netflix();

  function seekTo(t) {
    var now = read(v);
    var top = now.length ? Math.max(0, now.length - 1) : t;
    t = Math.max(0, Math.min(top, t));
    if (p) { try { p.seek(Math.round(t * 1000)); return t; } catch (e) { /* the element, as a last resort */ } }
    v.currentTime = t;
    return t;
  }

  // What the page will say once this press has landed: the room reads the
  // page over and over until it says that, and answers the phone then.
  // Before, every press waited a flat 0.35 s for one read, and that was the
  // whole cost of a video button: 390 ms a press in the record, where a
  // click on the page costs 16 ms (2026-11-13). A press that cannot say
  // what to expect leaves `want` null and keeps the old single read.
  var say = '', want = null, y = youtube();
  if (verb === 'play') { if (p) p.play(); else if (y) y.playVideo(); else v.play(); want = {paused: false}; }
  else if (verb === 'pause') { if (p) p.pause(); else if (y) y.pauseVideo(); else v.pause(); want = {paused: true}; }
  else if (verb === 'toggle') {
    var paused = p ? p.isPaused() : v.paused || v.ended;
    if (p) { if (paused) p.play(); else p.pause(); }
    else if (y) { if (paused) y.playVideo(); else y.pauseVideo(); }
    else if (paused) v.play(); else v.pause();
    want = {paused: !paused};
  }
  else if (verb === 'seek') {
    var to = Number(arg.to);
    if (!isFinite(to)) return {ok: false, why: 'Say a time to jump to'};
    want = {at: seekTo(to)};
  }
  else if (verb === 'back' || verb === 'forward') {
    var step = Math.max(1, Math.min(600, Number(arg.seconds) || 10));
    want = {at: seekTo(read(v).at + (verb === 'back' ? -step : step))};
  }
  else if (verb === 'restart') { seekTo(0); if (p) p.play(); else if (y) y.playVideo(); else v.play(); want = {at: 0}; }
  else if (verb === 'mute') { v.muted = true; if (window.__jarvisSound) window.__jarvisSound.quiet = true; want = {muted: true}; }
  else if (verb === 'unmute') {
    v.muted = false;
    if (!levelKnows(v)) v.volume = Math.max(v.volume, 0.3);
    if (window.__jarvisSound) window.__jarvisSound.quiet = false;
    want = {muted: false};
  }
  else if (verb === 'skip') {
    var s = skipButton();
    if (!s) return {ok: false, why: 'Nothing to skip right now'};
    say = text(s) || 'Skipped';
    press(s);
  }
  // Where the Skip button is, for a real click by the room. YouTube ignores
  // a script's click: 23 of 27 Skip presses on 22 Oct left the ad playing.
  // During an ad with no Skip button yet, it says when the ad ends.
  else if (verb === 'skip_at') {
    var sb = skipButton();
    if (!sb) {
      var left = adOn() && isFinite(v.duration) ? Math.max(0, Math.round(v.duration - v.currentTime)) : null;
      return {ok: false, ad: adOn(), why: left !== null ? 'The ad ends in ' + left + ' s' : 'Nothing to skip right now'};
    }
    var br = sb.getBoundingClientRect();
    return {ok: true, verb: verb, say: text(sb) || 'Skip',
      click: {x: (br.left + br.width / 2) / innerWidth, y: (br.top + br.height / 2) / innerHeight}};
  }
  // Shorts keep the big player hidden, and its nextVideo() answered "Next
  // video" and changed nothing on the screen (the real YouTube, 2026-10-04).
  // The real Down and Up keys are what moved a Short, and a page cannot
  // press a real key, so it asks the room to.
  // Next during an ad jumped to another video, often with another ad (13 of
  // 71 living room Nexts). The room presses Skip instead when it is offered.
  else if (verb === 'next' && adOn()) {
    var ab = skipButton(), al = isFinite(v.duration) ? Math.max(0, Math.round(v.duration - v.currentTime)) : 0;
    return {ok: false, ad: true, skippable: !!ab, why: ab ? 'Skip the ad first' : 'The ad ends in ' + al + ' s'};
  }
  else if (shorts() && (verb === 'next' || verb === 'previous')) {
    return {ok: true, verb: verb, key: verb === 'next' ? 'down' : 'up', say: verb === 'next' ? 'Next video' : 'Previous video'};
  }
  else if (verb === 'next') {
    var n = nextButton();
    if (!n) {
      if (!arg.again) { wake(v); return {ok: false, retry: true, why: 'Waking the player'}; }
      return {ok: false, why: app ? 'There is no next one here' : 'This site has no next button I know'};
    }
    say = app === 'netflix' ? 'Next episode' : 'Next video';
    press(n);
  }
  else if (verb === 'previous') {
    // A video site's previous is the start of this one, the way a TV does it.
    seekTo(0);
    say = 'From the start';
  }
  else if (verb === 'captions') {
    var was = captionsState(v);
    if (app === 'youtube') {
      if (was === null || !press($('.ytp-subtitles-button'))) return {ok: false, why: 'This video has no captions'};
    } else if (p) {
      try {
        var list = p.getTextTrackList() || [];
        var none = list.filter(function (t) { return t.isNoneTrack || /^off$/i.test(t.displayName || ''); })[0];
        var real = list.filter(function (t) { return t !== none && !t.isForcedNarrative; });
        var pick = real.filter(function (t) { return /^en/i.test(t.bcp47 || t.language || ''); })[0] || real[0];
        var want2 = was ? none : pick;
        if (!want2) return {ok: false, why: 'This title has no captions'};
        p.setTextTrack(want2);
      } catch (e) { return {ok: false, why: 'Netflix would not change the captions'}; }
    } else {
      var tracks = [].slice.call(v.textTracks || []).filter(function (t) { return /subtitles|captions/.test(t.kind); });
      if (!tracks.length) return {ok: false, why: 'This video has no captions'};
      tracks.forEach(function (t, i) { t.mode = !was && i === 0 ? 'showing' : 'disabled'; });
    }
    say = was ? 'Captions off' : 'Captions on';
    want = {captions: !was};
  }
  else if (verb === 'fullscreen' || verb === 'exit_fullscreen') {
    // Two buttons, not a toggle: a press never undoes what is already true.
    var on = fullscreenNow(), enter = verb === 'fullscreen';
    // A page still pinned (ytStuck) is let go by the press out.
    if (on === enter && (enter || !fullEl())) return {ok: true, verb: verb, want: {fullscreen: enter},
      say: enter ? 'Already full screen' : 'Not full screen'};
    if (app === 'youtube') {
      // Only the player on screen has a full screen. The hidden player on a
      // menu or under Shorts took the press before, pinned the whole page,
      // and never let it go: the page stopped scrolling until Escape.
      var mp = ytPlayer(), own = !!(mp && mp.classList.contains('ytp-fullscreen')), b = ytFullButton();
      if (enter) {
        if (!watched() || !b) return {ok: false, why: shorts() ? 'Shorts have no full screen' : 'No video on this page'};
        ytFull(3);
      } else if (own && b) press(b);
      else unpin();   // the page was pinned with no player in it
      say = enter ? 'Full screen' : 'Full screen off';
      want = {fullscreen: enter};
    }
    else {
      var box = app === 'netflix' ? ($('.watch-video') || v.parentElement) : (v.parentElement || v);
      try {
        if (!enter) (document.exitFullscreen || document.webkitExitFullscreen).call(document);
        else if (box.requestFullscreen) box.requestFullscreen();
        else if (box.webkitRequestFullscreen) box.webkitRequestFullscreen();
      } catch (e) { return {ok: false, why: 'This player will not go full screen'}; }
      say = enter ? 'Full screen' : 'Full screen off';
      want = {fullscreen: enter};
    }
  }
  else if (verb === 'like' || verb === 'shuffle') return {ok: false, why: 'Only the music apps have ' + verb};
  else if (verb === 'comments') return {ok: false, why: 'Only YouTube, TikTok and Reels have comments here'};
  else if (verb === 'save' || verb === 'speed') return {ok: false, why: 'Only TikTok and Reels have ' + verb + ' here'};
  else return {ok: false, why: 'I do not know how to ' + verb};
  var done = {ok: true, verb: verb, say: say};
  if (want) done.want = want;
  return done;
})
