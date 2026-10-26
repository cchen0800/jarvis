// Ultra scroll's eye inside one TikTok or Reels feed page, on both TVs.
//
// The TV app (UltraGrid.swift) and the living room's Chrome (browser.mjs)
// run it in every feed twice a second, in a script world of their own that
// the site can neither see nor call into. Each caller wraps it as
// `(<this file>)(verb, quiet)` and reads back what the feed is showing.
//
// Chris, 2026-10-25: "the whole entire thing is not cropped properly, i just
// want to see the video only", and "when i add multiple they all lag and
// start on the same one". So it says three things:
//
//   rect   where the video on screen sits in the page. The TV shows that
//          box and nothing else of the page: no menu, no buttons. TikTok
//          puts it at 88,158 (430 by 765) of the 608 by 1080 page, Reels at
//          33,76 (470 by 839), measured signed out on 2026-10-25.
//   id     which video it is. Two feeds on the same video is the fault, so
//          the TV moves one of them on. TikTok's id is in the player's
//          wrapper (xgwrapper-0-<id>), Reels' in the address (/reels/<id>/).
//   open   a sheet is over the page (comments, a sign-in), so the TV shows
//          the whole page and the sheet can be read.
//
// It also hides what the site draws over the video (the name, the caption,
// the song, the progress line, the play button), and nudges a video that
// says it plays but has not moved for 2 seconds: on 2026-10-25 two of four
// TikTok feeds stood on their first frame that way.
//
// Verbs:
//   tick   the reading above
//   go     play the video on screen now: a feed held back silent (a spare)
//          has just come on screen. Its first play was refused while held.
//
// `quiet` keeps every video muted, for a test on a laptop.
(function (verb, quiet) {
  'use strict';
  var mem = window.__jarvisUltra || (window.__jarvisUltra = {t: -1, still: 0, nudged: 0});
  var mid = innerHeight / 2;
  var tiktok = /(^|\.)tiktok\.com$/.test(location.hostname);
  var box = function (el) { return el.getBoundingClientRect(); };
  var shown = function (el) {
    if (!el) return false;
    var r = box(el);
    return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden';
  };
  // `a` fits inside `b`, give or take 3 pixels. TikTok wraps its video in
  // boxes of no height, which fit too.
  var inside = function (a, b) {
    return a.left > b.left - 3 && a.top > b.top - 3 && a.right < b.right + 3 && a.bottom < b.bottom + 3;
  };
  var PICTURE = /^(IMG|CANVAS|PICTURE|VIDEO)$/;

  // The video across the middle of the page: the one being watched.
  var video = null;
  [].forEach.call(document.querySelectorAll('video'), function (v) {
    var r = box(v);
    if (!video && r.width > 40 && r.top <= mid && r.bottom >= mid) video = v;
  });

  // Hide what sits on top of each video, inside the video's own box: the
  // box is the highest element that fits inside the video's size. TikTok's
  // caption layer is the video's full size, so size alone says nothing. A
  // picture stays (the video's still while it loads, TikTok's blurred
  // backdrop), and so does a box that holds only a picture and no words.
  if (!document.getElementById('jarvis-ultra-style')) {
    var style = document.createElement('style');
    style.id = 'jarvis-ultra-style';
    style.textContent = '[data-jarvis-ultra-hide]{visibility:hidden!important;opacity:0!important}';
    (document.head || document.documentElement).appendChild(style);
  }
  [].forEach.call(document.querySelectorAll('video'), function (v) {
    var r = box(v);
    if (r.width < 40) return;
    var path = [v], top = v;
    while (top.parentElement && top.parentElement !== document.body && inside(box(top.parentElement), r)) {
      top = top.parentElement;
      path.push(top);
    }
    path.forEach(function (node) {
      if (node === v) return;
      [].forEach.call(node.children, function (child) {
        if (path.indexOf(child) >= 0 || child.hasAttribute('data-jarvis-ultra-hide')) return;
        if (PICTURE.test(child.tagName)) return;
        if (!child.textContent.trim() && child.querySelector('img, canvas, picture, video')) return;
        child.setAttribute('data-jarvis-ultra-hide', '');
      });
    });
  });

  // A sheet over the page: comments, a sign-in, a question.
  var open = false;
  [].forEach.call(document.querySelectorAll('[role="dialog"], [aria-modal="true"]'), function (d) {
    var r = box(d);
    if (!open && shown(d) && r.width * r.height > innerWidth * innerHeight * 0.1) open = true;
  });
  if (tiktok && (shown(document.querySelector('aside button[aria-label="exit"]')) || /\/video\//.test(location.pathname))) open = true;

  var id = '';
  if (video && tiktok) {
    var wrap = video.closest('[id^="xgwrapper-"]');
    if (wrap) id = wrap.id.split('-').pop();
  } else if (!tiktok) {
    var m = /^\/reels?\/([^/]+)/.exec(location.pathname);
    if (m) id = m[1];
  }

  if (video) {
    if (verb === 'go' && video.paused) {
      var p = video.play();
      if (p && p.catch) p.catch(function () {});
    }
    if (!quiet && video.muted && !video.paused) video.muted = false;
    // Stuck: playing, enough data, and the same time for 4 readings.
    var t = video.currentTime;
    if (!video.paused && video.readyState >= 3 && t === mem.t) mem.still += 1; else mem.still = 0;
    mem.t = t;
    if (mem.still >= 4 && Date.now() - mem.nudged > 4000) {
      mem.nudged = Date.now();
      mem.still = 0;
      video.pause();
      var q = video.play();
      if (q && q.catch) q.catch(function () {});
    }
  }

  var rect = null;
  if (video) {
    var b = box(video);
    rect = [Math.round(b.left), Math.round(b.top), Math.round(b.width), Math.round(b.height)];
  }
  // Frames the video dropped and drew, for a test to measure lag by.
  var quality = video && video.getVideoPlaybackQuality ? video.getVideoPlaybackQuality() : null;
  return {ok: true, id: id, rect: rect, open: open, playing: Boolean(video && !video.paused),
          t: video ? Math.round(video.currentTime * 10) / 10 : null,
          dropped: quality ? quality.droppedVideoFrames : null, frames: quality ? quality.totalVideoFrames : null,
          w: innerWidth, h: innerHeight};
})
