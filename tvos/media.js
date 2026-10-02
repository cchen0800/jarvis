// The phone's video controls, run inside the page that is playing.
//
// One function for both TVs: the bedroom's panel runs it through
// BurseStage (tvos/bridge.js hands it to the app), the living room's Chrome
// through the P3's DevTools link (livingroom/browser.mjs). Each caller wraps
// it as `(<this file>)(verb, {seconds, to})` and reads back a plain object.
//
// Verbs:
//   status            what is playing: title, time, length, paused, what can be skipped
//   play, pause, toggle
//   seek {to}         jump to a time, in seconds
//   back, forward {seconds}
//   next              the next video or episode
//   skip              the intro, the recap or the ad, when the site offers to skip it
//   captions          captions on or off
//   fullscreen        the player's own full screen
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
    : /(^|\.)netflix\.com$/.test(host) ? 'netflix' : null;
  var $ = function (q) { try { return document.querySelector(q); } catch (e) { return null; } };
  var shown = function (el) {
    if (!el) return false;
    var r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  };
  var text = function (el) { return el ? (el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim() : ''; };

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
      return b.getAttribute('aria-pressed') === 'true';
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
    var at = v ? v.currentTime : 0, length = v ? v.duration : 0, paused = v ? v.paused : true;
    if (p) {
      try {
        at = p.getCurrentTime() / 1000;
        length = p.getDuration() / 1000;
        paused = p.isPaused();
      } catch (e) { /* the element's own numbers stand */ }
    }
    var skip = skipButton();
    return {
      ok: true, found: !!v, app: app, title: title(v),
      at: Math.max(0, Math.round(at || 0)),
      length: isFinite(length) && length > 0 ? Math.round(length) : 0,
      paused: !!paused, muted: !!(v && v.muted),
      skip: skip ? (text(skip) || 'Skip') : null,
      next: !!(app === 'netflix' || nextButton()),
      captions: captionsState(v)
    };
  }

  var v = film();
  if (verb === 'status') return read(v);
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
    var paused = p ? p.isPaused() : v.paused;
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
        var want = was ? none : pick;
        if (!want) return {ok: false, why: 'This title has no captions'};
        p.setTextTrack(want);
      } catch (e) { return {ok: false, why: 'Netflix would not change the captions'}; }
    } else {
      var tracks = [].slice.call(v.textTracks || []).filter(function (t) { return /subtitles|captions/.test(t.kind); });
      if (!tracks.length) return {ok: false, why: 'This video has no captions'};
      tracks.forEach(function (t, i) { t.mode = !was && i === 0 ? 'showing' : 'disabled'; });
    }
    say = was ? 'Captions off' : 'Captions on';
  }
  else if (verb === 'fullscreen') {
    if (app === 'youtube' && press($('.ytp-fullscreen-button'))) say = 'Full screen';
    else {
      var box = app === 'netflix' ? ($('.watch-video') || v.parentElement) : (v.parentElement || v);
      try {
        if (document.fullscreenElement) document.exitFullscreen();
        else if (box.requestFullscreen) box.requestFullscreen();
        else if (box.webkitRequestFullscreen) box.webkitRequestFullscreen();
      } catch (e) { return {ok: false, why: 'This player will not go full screen'}; }
      say = 'Full screen';
    }
  }
  else return {ok: false, why: 'I do not know how to ' + verb};
  return {ok: true, verb: verb, say: say};
})
