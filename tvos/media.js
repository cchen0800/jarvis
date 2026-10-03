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
//   next, previous    the next or the last video, episode or song
//   skip              the intro, the recap or the ad, when the site offers to skip it
//   captions          captions on or off
//   fullscreen        the player's own full screen (a press while full screen does nothing)
//   exit_fullscreen   back out of it (a press while not full screen does nothing)
//   like, shuffle     the music player's own heart and shuffle (Spotify, Apple Music)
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
// Netflix every seek goes through the site's own player. YouTube and every
// other site take the video element as it is.
(function (verb, arg) {
  'use strict';
  arg = arg || {};
  var host = location.hostname.replace(/^www\./, '');
  var app = /(^|\.)youtube\.com$/.test(host) ? 'youtube'
    : /(^|\.)netflix\.com$/.test(host) ? 'netflix'
    : /(^|\.)spotify\.com$/.test(host) ? 'spotify'
    : /(^|\.)music\.apple\.com$/.test(host) ? 'applemusic' : null;
  var music = app === 'spotify' || app === 'applemusic';
  var $ = function (q) { try { return document.querySelector(q); } catch (e) { return null; } };
  var shown = function (el) {
    if (!el) return false;
    var r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  };
  var text = function (el) { return el ? (el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim() : ''; };
  var label = function (el) { return el ? (el.getAttribute('aria-label') || el.getAttribute('title') || text(el)) : ''; };

  // The film, not the muted preview in the sidebar: a video that has loaded
  // something beats one that has not, and the biggest beats the rest.
  function film() {
    var all = [].slice.call(document.querySelectorAll('video, audio'));
    var best = null, score = -1;
    all.forEach(function (m) {
      var r = m.getBoundingClientRect();
      var s = (m.readyState > 0 ? 1e9 : 0) + (m.tagName === 'VIDEO' ? r.width * r.height : 1);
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
  var PLAYER = {youtube: /^\/(watch|shorts\/|live\/|embed\/)/, netflix: /^\/watch\//};
  function share(m) {
    var full = document.fullscreenElement || document.webkitFullscreenElement;
    if (full && (full === m || full.contains(m))) return 1;
    var r = m.getBoundingClientRect();
    var w = Math.max(0, Math.min(r.right, innerWidth) - Math.max(r.left, 0));
    var h = Math.max(0, Math.min(r.bottom, innerHeight) - Math.max(r.top, 0));
    return w * h / Math.max(1, innerWidth * innerHeight);
  }
  function watched() {
    if (PLAYER[app]) {
      // YouTube's TV page keeps its place after the #.
      var path = /^#\//.test(location.hash) ? location.hash.slice(1) : location.pathname;
      return PLAYER[app].test(path) ? film() : null;
    }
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
  function fullscreenNow() {
    if (document.fullscreenElement || document.webkitFullscreenElement) return true;
    var mp = app === 'youtube' && $('#movie_player');
    return !!(mp && mp.classList.contains('ytp-fullscreen'));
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
      next: !!(app === 'netflix' || nextButton()),
      captions: captionsState(v),
      fullscreen: fullscreenNow()
    };
  }

  // A press still finds a video on a menu (a voice "pause" stops a trailer),
  // but only a video that is on makes the phone show its buttons.
  if (verb === 'status') return read(watched());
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

  var say = '';
  if (verb === 'play') { if (p) p.play(); else v.play(); }
  else if (verb === 'pause') { if (p) p.pause(); else v.pause(); }
  else if (verb === 'toggle') {
    var paused = p ? p.isPaused() : v.paused || v.ended;
    if (p) { if (paused) p.play(); else p.pause(); }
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
  else if (verb === 'restart') { seekTo(0); if (p) p.play(); else v.play(); }
  else if (verb === 'mute') v.muted = true;
  else if (verb === 'unmute') { v.muted = false; v.volume = Math.max(v.volume, 0.3); }
  else if (verb === 'skip') {
    var s = skipButton();
    if (!s) return {ok: false, why: 'Nothing to skip right now'};
    say = text(s) || 'Skipped';
    press(s);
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
    if (app === 'youtube' && press($('.ytp-fullscreen-button'))) say = enter ? 'Full screen' : 'Full screen off';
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
  else return {ok: false, why: 'I do not know how to ' + verb};
  return {ok: true, verb: verb, say: say};
})
