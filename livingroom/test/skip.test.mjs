// The phone's Skip skips the ad (the audit of 2026-10-25: a script's click
// left the ad playing in 23 of 27 Skip presses, and the card named the ad's
// file as the title). tvos/media.js says where the button is; the room
// clicks it for real and looks again. The same as the bedroom's
// tests/test_skip_is_a_real_click.py.
import test from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { createApp } from '../server.mjs';
import { mediaScript } from '../browser.mjs';

// A YouTube watch page during an ad: a player with the ad mark, the ad as
// the video, the real title on the page, and the Skip button.
function adPage({ad = true, skip = true} = {}) {
  const el = (box, more = {}) => ({getBoundingClientRect: () => box, style: {}, getAttribute: () => null,
    innerText: '', click() { this.clicked = (this.clicked || 0) + 1; }, ...more});
  const player = el({left: 0, top: 0, width: 1920, height: 1080}, {classList: {contains: c => ad && c === 'ad-showing'}});
  const button = el({left: 1700, top: 900, width: 100, height: 40}, {innerText: 'Skip'});
  const h1 = el({left: 0, top: 0, width: 10, height: 10}, {innerText: 'Rhiannon'});
  const v = {tagName: 'VIDEO', readyState: 4, currentTime: 3, duration: 15, paused: false, muted: false, textTracks: [],
    getBoundingClientRect: () => ({left: 0, top: 0, width: 1920, height: 1080, right: 1920, bottom: 1080}), parentElement: player};
  const by = {'#movie_player': player, 'h1.ytd-watch-metadata': h1, '.ytp-skip-ad-button': skip ? button : null};
  const document = {
    title: 'Rhiannon - YouTube',
    querySelector: q => q.split(', ').map(k => by[k]).find(Boolean) || null,
    querySelectorAll: q => q === 'video, audio' ? [v] : q.split(', ').map(k => by[k]).filter(Boolean),
    body: el({left: 0, top: 0, width: 1, height: 1}),
  };
  const run = new Function('location', 'document', 'navigator', 'window', 'MouseEvent', 'innerWidth', 'innerHeight',
    'getComputedStyle', 'return (' + mediaScript() + ')');
  const fn = run({hostname: 'www.youtube.com', pathname: '/watch', search: '?v=abcdefghijk', href: 'https://www.youtube.com/watch?v=abcdefghijk'},
    document, {mediaSession: {metadata: {title: '01_200826_v_w_05_cy_tcF_topMix'}}}, {}, class {}, 1920, 1080,
    () => ({display: 'block', visibility: 'visible', opacity: '1'}));
  return {call: (verb, arg = {}) => fn(verb, arg), button};
}

test('during an ad the card keeps the real title and says how long the ad has left', () => {
  const s = adPage().call('status');
  assert.equal(s.ad, true);
  assert.equal(s.ad_left, 12);
  assert.equal(s.title, 'Rhiannon');
});

test('Skip says where its button is, and presses nothing itself', () => {
  const p = adPage();
  const got = p.call('skip_at');
  assert.equal(got.ok, true);
  assert.ok(Math.abs(got.click.x - 1750 / 1920) < 0.01 && Math.abs(got.click.y - 920 / 1080) < 0.01, JSON.stringify(got.click));
  assert.equal(p.button.clicked, undefined);
  const early = adPage({skip: false}).call('skip_at');
  assert.deepEqual([early.ok, early.why], [false, 'The ad ends in 12 s']);
  const next = adPage().call('next');
  assert.deepEqual([next.ok, next.ad, next.skippable], [false, true, true]);
});

test('the room clicks the button for real, and says when the ad plays on', async t => {
  const seen=[];let ad=true;
  const browser={status:async()=>({connected:true,title:'x',url:'https://www.youtube.com/watch?v=abcdefghijk'}),
    media:async verb=> {
      if(verb==='skip_at') return {ok:true,click:{x:0.9,y:0.85}};
      if(verb==='status') return {ok:true,found:true,title:'Rhiannon',ad,at:3,length:15};
      seen.push(verb);return {ok:true};
    },
    input:async a=> {seen.push([a.type,a.x,a.y]);}};
  const app=createApp({browser});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=> {app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  const post=(path,body,cookie='')=>fetch(base+path,{method:'POST',headers:{Origin:base,'Content-Type':'application/json','X-Jarvis-Remote':'1',Cookie:cookie},body:JSON.stringify(body)});
  const cookie=(await post('/api/pair',{pin:app.pairing.pin})).headers.get('set-cookie').split(';')[0];
  const stuck=await (await post('/api/actions',{actions:[{type:'media',verb:'skip'}]},cookie)).json();
  assert.deepEqual(seen,[['click',0.9,0.85]],'a real click, no script press');
  assert.match(JSON.stringify(stuck),/The ad would not skip/);
  ad=false;seen.length=0;
  const done=await (await post('/api/actions',{actions:[{type:'media',verb:'skip'}]},cookie)).json();
  assert.equal(done.message,'Skipped');
});
