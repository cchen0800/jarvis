// Ultra scroll's buttons, run inside one TikTok or Reels feed page.
//
// One function for both TVs: the bedroom's feeds run it through BurseStage
// (tvos/bridge.js hands it to the app with each press), the living room's
// Chrome through the P3's DevTools link (livingroom/browser.mjs). Each caller
// wraps it as `(<this file>)(verb)` and reads back {ok, say} or {ok:false, why}.
//
// Verbs:
//   like       like the video on screen, or take the like back
//   comments   open the comments, or close them when they are open
//   save       save the video (TikTok calls it Favorites), or take it out
//   pause      pause the video on screen, or play it again
//   back       close the comments when they are open, and nothing else:
//              the remote's Back over the grid (no answer means Home)
//
// It acts on the video in the middle of the page, the one being watched,
// and presses the site's own button, so the site counts the like as a
// person's. Measured on 2026-10-02: TikTok marks its buttons with data-e2e
// (like-icon, comment-icon, favorite-icon) and closes comments with an
// "exit" button; Instagram labels its icons (Like/Unlike, Comment,
// Save/Remove, Close). Reels' signed in comments and Save are unproven.
(function (verb) {
  'use strict';
  var mid = innerHeight / 2;
  var tiktok = /(^|\.)tiktok\.com$/.test(location.hostname);
  var shown = function (el) {
    var r = el && el.getBoundingClientRect();
    return Boolean(r && r.width > 0 && r.height > 0);
  };
  // Of the matches, the one nearest the middle of the screen.
  function nearest(selector) {
    var best = null, gap = Infinity;
    [].forEach.call(document.querySelectorAll(selector), function (el) {
      if (!shown(el)) return;
      var r = el.getBoundingClientRect(), d = Math.abs(r.top + r.height / 2 - mid);
      if (d < gap) { gap = d; best = el; }
    });
    return best;
  }
  var press = function (el) {
    var target = el && (el.closest('button, [role="button"], a') || el);
    if (!target) return false;
    target.click();
    return true;
  };
  // TikTok: the feed item across the middle, or the page itself when one
  // video is open with its comments beside it.
  function item() {
    var hit = null;
    [].forEach.call(document.querySelectorAll('[data-e2e="recommend-list-item-container"]'), function (el) {
      var r = el.getBoundingClientRect();
      if (!hit && r.top <= mid && r.bottom >= mid) hit = el;
    });
    return hit || document;
  }
  function tt(name) {
    var scope = item(), el = scope.querySelector('[data-e2e="' + name + '"]');
    return el && shown(el) ? el : nearest('[data-e2e="' + name + '"]');
  }
  var ig = function () {
    var labels = [].slice.call(arguments);
    return nearest(labels.map(function (l) { return 'svg[aria-label="' + l + '"]'; }).join(','));
  };
  var label = function (el) { return el ? (el.getAttribute('aria-label') || '') : ''; };
  var no = function (why) { return {ok: false, why: why}; };

  if (verb === 'pause') {
    var v = nearest('video');
    if (!v) return no('no video on screen');
    if (v.paused) { var p = v.play(); if (p && p.catch) p.catch(function () {}); return {ok: true, say: 'Playing'}; }
    v.pause();
    return {ok: true, say: 'Paused'};
  }
  if (verb === 'like') {
    if (tiktok) {
      var like = tt('like-icon');
      if (!like) return no('no like button on screen');
      var was = like.getAttribute('aria-pressed') === 'true';
      press(like);
      return {ok: true, say: was ? 'Like taken back' : 'Liked'};
    }
    var heart = ig('Like', 'Unlike');
    if (!heart) return no('no like button on screen');
    var liked = label(heart) === 'Unlike';
    press(heart);
    return {ok: true, say: liked ? 'Like taken back' : 'Liked'};
  }
  if (verb === 'save') {
    if (tiktok) {
      var fav = tt('favorite-icon');
      if (!fav) return no('no save button on screen');
      var saved = /^remove/i.test(label(fav)) || fav.getAttribute('aria-pressed') === 'true';
      press(fav);
      return {ok: true, say: saved ? 'Taken out of Favorites' : 'Saved to Favorites'};
    }
    var flag = ig('Save', 'Remove');
    if (!flag) return no('no save button on screen');
    var kept = label(flag) === 'Remove';
    press(flag);
    return {ok: true, say: kept ? 'Taken out of Saved' : 'Saved'};
  }
  if (verb === 'comments') {
    if (tiktok) {
      var exit = document.querySelector('aside button[aria-label="exit"]');
      if (shown(exit)) { press(exit); return {ok: true, say: 'Comments closed'}; }
      var bubble = tt('comment-icon');
      if (!bubble) return no('no comments button on screen');
      press(bubble);
      return {ok: true, say: 'Comments open'};
    }
    var close = nearest('[role="dialog"] svg[aria-label="Close"], svg[aria-label="Close"]');
    if (close) { press(close); return {ok: true, say: 'Comments closed'}; }
    var talk = ig('Comment');
    if (!talk) return no('no comments button on screen');
    press(talk);
    return {ok: true, say: 'Comments open'};
  }
  if (verb === 'back') {
    if (tiktok) {
      var out = document.querySelector('aside button[aria-label="exit"]');
      if (shown(out)) { press(out); return {ok: true, say: 'Comments closed'}; }
      return no('nothing is open');
    }
    var shut = nearest('[role="dialog"] svg[aria-label="Close"]');
    if (shut) { press(shut); return {ok: true, say: 'Comments closed'}; }
    return no('nothing is open');
  }
  return no('unknown button');
})
