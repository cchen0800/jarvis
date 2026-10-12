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
  function fullscreenNow() {
    if (fullEl()) return true;
    var mp = app === 'youtube' && ytPlayer();
    return !!(mp && mp.classList.contains('ytp-fullscreen'));
  }
  // YouTube's own player, the one that may pause. A pause of its video
  // element behind its back did not hold while a video was starting: two
  // presses in ten on the real site, the player started the video again and
  // it played on (2026-10-04).
  function youtube() {
    var mp = app === 'youtube' && (ytPlayer() || $('#movie_player'));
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
      return {ok: true, verb: verb, say: ''};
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
      b = app === 'tiktok' ? tiktokButton('favorite-icon') : igIcon('Save', 'Remove');
      if (!b) return {ok: false, why: 'No save button on screen'};
      was = app === 'tiktok' ? /^remove/i.test(label(b)) || b.getAttribute('aria-pressed') === 'true' : label(b) === 'Remove';
      pressOwn(b);
      return {ok: true, verb: what, say: was ? 'Taken out of your saves' : 'Saved'};
    }
    // Comments: the way out first, so a second press closes them.
    b = app === 'tiktok' ? all('aside button[aria-label="exit"]').filter(shown)[0]
      : nearest('[role="dialog"] svg[aria-label="Close"], svg[aria-label="Close"]');
    if (b) { pressOwn(b); return {ok: true, verb: what, say: 'Comments closed'}; }
    b = app === 'tiktok' ? tiktokButton('comment-icon') : igIcon('Comment');
    if (!b) return {ok: false, why: 'No comments button on screen'};
    pressOwn(b);
    return {ok: true, verb: what, say: 'Comments open'};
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
    else { v.muted = false; v.volume = Math.max(v.volume || 0, 0.3); }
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
  if (feed) {
    if (!window.__jarvisSound) window.__jarvisSound = {quiet: false, clip: null, tries: 0, timer: setInterval(soundOn, 1000)};
    if (verb !== 'mute') soundOn();
    if (verb === 'like' || verb === 'comments' || verb === 'save') return feedPress(verb);
    if (verb === 'speed') return speedPress();
  }

  // ------------------------------------------------------------------ video
  function title(v) {
    var t = '';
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
    // seen stands in until the page changes.
    var key = location.pathname;
    if (t) window.__jarvisTitle = {key: key, t: t};
    else if (window.__jarvisTitle && window.__jarvisTitle.key === key) t = window.__jarvisTitle.t;
    if (!t) t = (document.title || '').replace(/\s*[-|·]\s*(YouTube|Netflix)\s*$/i, '').trim();
    return t;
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
    var skip = skipButton();
    return {
      ok: true, found: !!v, app: app, kind: v && v.tagName === 'AUDIO' ? 'music' : 'video', title: title(v),
      at: Math.max(0, Math.round(at || 0)),
      length: isFinite(length) && length > 0 ? Math.round(length) : 0,
      paused: !!paused, muted: !!(v && v.muted),
      skip: skip ? (text(skip) || 'Skip') : null,
      next: !!(app === 'netflix' || shorts() || nextButton()),
      captions: captionsState(v),
      fullscreen: fullscreenNow()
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
    return row;
  }
  var v = watched() || film();
  if (!v) return {ok: false, why: 'Nothing is playing on this page'};
  var p = netflix();

  function seekTo(t) {
    var now = read(v);
    var top = now.length ? Math.max(0, now.length - 1) : t;
    t = Math.max(0, Math.min(top, t));
    if (p) { try { p.seek(Math.round(t * 1000)); return; } catch (e) { /* the element, as a last resort */ } }
    v.currentTime = t;
  }

  var say = '', y = youtube();
  if (verb === 'play') { if (p) p.play(); else if (y) y.playVideo(); else v.play(); }
  else if (verb === 'pause') { if (p) p.pause(); else if (y) y.pauseVideo(); else v.pause(); }
  else if (verb === 'toggle') {
    var paused = p ? p.isPaused() : v.paused || v.ended;
    if (p) { if (paused) p.play(); else p.pause(); }
    else if (y) { if (paused) y.playVideo(); else y.pauseVideo(); }
    else if (paused) v.play(); else v.pause();
  }
  else if (verb === 'seek') {
    var to = Number(arg.to);
    if (!isFinite(to)) return {ok: false, why: 'Say a time to jump to'};
    seekTo(to);
  }
  else if (verb === 'back' || verb === 'forward') {
    var step = Math.max(1, Math.min(600, Number(arg.seconds) || 10));
    seekTo(read(v).at + (verb === 'back' ? -step : step));
  }
  else if (verb === 'restart') { seekTo(0); if (p) p.play(); else if (y) y.playVideo(); else v.play(); }
  else if (verb === 'mute') { v.muted = true; if (window.__jarvisSound) window.__jarvisSound.quiet = true; }
  else if (verb === 'unmute') { v.muted = false; v.volume = Math.max(v.volume, 0.3); if (window.__jarvisSound) window.__jarvisSound.quiet = false; }
  else if (verb === 'skip') {
    var s = skipButton();
    if (!s) return {ok: false, why: 'Nothing to skip right now'};
    say = text(s) || 'Skipped';
    press(s);
  }
  // Shorts keep the big player hidden, and its nextVideo() answered "Next
  // video" and changed nothing on the screen (the real YouTube, 2026-10-04).
  // The real Down and Up keys are what moved a Short, and a page cannot
  // press a real key, so it asks the room to.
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
  }
  else if (verb === 'fullscreen' || verb === 'exit_fullscreen') {
    // Two buttons, not a toggle: a press never undoes what is already true.
    var on = fullscreenNow(), enter = verb === 'fullscreen';
    if (on === enter) return {ok: true, verb: verb, say: enter ? 'Already full screen' : 'Not full screen'};
    if (app === 'youtube') {
      // Only the player on screen has a full screen. The hidden player on a
      // menu or under Shorts took the press before, pinned the whole page,
      // and never let it go: the page stopped scrolling until Escape.
      var mp = ytPlayer(), own = !!(mp && mp.classList.contains('ytp-fullscreen')), b = ytFullButton();
      if (enter) {
        if (!watched() || !b) return {ok: false, why: shorts() ? 'Shorts have no full screen' : 'No video on this page'};
        press(b);
      } else if (own && b) press(b);
      else unpin();   // the page was pinned with no player in it
      say = enter ? 'Full screen' : 'Full screen off';
    }
    else {
      var box = app === 'netflix' ? ($('.watch-video') || v.parentElement) : (v.parentElement || v);
      try {
        if (!enter) (document.exitFullscreen || document.webkitExitFullscreen).call(document);
        else if (box.requestFullscreen) box.requestFullscreen();
        else if (box.webkitRequestFullscreen) box.webkitRequestFullscreen();
      } catch (e) { return {ok: false, why: 'This player will not go full screen'}; }
      say = enter ? 'Full screen' : 'Full screen off';
    }
  }
  else if (verb === 'like' || verb === 'shuffle') return {ok: false, why: 'Only the music apps have ' + verb};
  else if (verb === 'comments' || verb === 'save' || verb === 'speed') return {ok: false, why: 'Only TikTok and Reels have ' + verb + ' here'};
  else return {ok: false, why: 'I do not know how to ' + verb};
  return {ok: true, verb: verb, say: say};
})
