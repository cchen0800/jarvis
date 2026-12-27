// The bedroom's stage link, for the launcher as the TV's only page.
//
// Since 2026-09-30 BurseStage.app opens the launcher (tvos/home.html) instead
// of the old stage (web/os.html, built from ui/). Chris chose it: no circle,
// no answers or drawings on screen, just the apps. The app still owns the
// browser panel that plays them, so this file keeps the one channel the old
// stage had (ported from ui/src/bridge.js):
//
//   - say hello, so the app starts its state feed and can post results;
//   - open, move and close the panel when the state says so;
//   - pass every act on to the panel, exactly once per id;
//   - take the launcher's own acts (tvos_key, tvos_click, tvos_standby):
//     the remote's presses while no app is open;
//   - and move the launcher's highlight under the remote's pointer, which
//     rides in the state and is drawn by the app itself.
//
// Loaded only when the server serves home.html as the stage (data-stage="1").
(() => {
  'use strict';
  const body=document.body;
  const NATIVE=!!(window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.burse);
  const native=msg=>{if(NATIVE) window.webkit.messageHandlers.burse.postMessage(msg);};
  const TOKEN=body.dataset.token && !body.dataset.token.startsWith('__')?body.dataset.token:'';

  // Say what went wrong out loud: a page that fails silently looks exactly
  // like a room with nothing to say.
  const trouble=(where,e)=>{try {native({action:'trouble',where,why:String((e && (e.stack || e.message)) || e).slice(0,300)});} catch {}};
  addEventListener('error',e=>trouble('window',e.error || e.message));
  native({action:'hello',base:location.origin,token:TOKEN});

  // --- acts: things done to the page, fired once per id -------------------
  const CURSOR='burse-last-act-v1';
  let lastAct=0,lastEpoch='';
  try {const saved=JSON.parse(localStorage.getItem(CURSOR) || '{}');lastEpoch=String(saved.epoch || '');lastAct=Math.max(0,Number(saved.id) || 0);} catch {}
  const remember=(epoch,id)=>{lastEpoch=epoch;lastAct=id;try {localStorage.setItem(CURSOR,JSON.stringify({epoch,id}));} catch {}};
  // The video controls (tvos/media.js) run inside the playing page. The
  // app evaluates whatever script rides with a media act, so this page reads
  // the file and sends it with each one; before it arrives, the app's own
  // older controls answer. A copy a minute old is read again, so a new
  // media.js reaches the TV without restarting the app.
  let MEDIA='',mediaRead=0;
  const MEDIA_URL=new URL('media.js',document.currentScript?.src || location.origin+'/tvos/');
  const readMediaFile=()=>{
    mediaRead=Date.now();
    fetch(MEDIA_URL,{cache:'no-store'}).then(r=>r.ok?r.text():'').then(t=>{if(t.trim()) MEDIA=t.trim();}).catch(()=>{});
  };
  readMediaFile();
  const mediaCall=(verb,arg)=>`(\n${MEDIA}\n)(${JSON.stringify(verb)},${JSON.stringify(arg)})`;
  const media=a=>{
    if(Date.now()-mediaRead>60000) readMediaFile();
    const out={action:'panelMedia',verb:a.verb,seconds:a.seconds,id:a.id};
    if(!MEDIA) return out;
    out.script=mediaCall(a.verb,{seconds:a.seconds,to:a.to,again:!!a.again});
    // A look after the change, so the answer is what the video does now.
    // Not after a read (the list of videos) or a scroll of the comments,
    // which change nothing a look would see.
    if(!['status','list','skip_at','comments_up','comments_down'].includes(a.verb)) out.readBack=mediaCall('status',{});
    return out;
  };
  // A scroll from the remote asks for a glide (real wheel events in the app,
  // BrowserPanel+Wheel.swift). `speed` and `hold` ride along from the room,
  // so they change with a push and not with a new build of the app.
  const PANEL={scroll:a=>({action:'panelScroll',to:a.to,amount:a.amount,glide:!!a.glide,speed:a.speed,hold:a.hold}),read:()=>({action:'panelRead'}),
    click:a=>({action:'panelClick',ref:a.ref,expect:a.expect,expectURL:a.expect_url,orderSelector:a.order_selector,expectOrder:a.expect_order,id:a.id}),
    type:a=>({action:'panelType',ref:a.ref,expect:a.expect,expectURL:a.expect_url,text:a.text,enter:a.enter,id:a.id}),
    media,nav:a=>({action:'panelNav',how:a.how,id:a.id}),
    key:a=>({action:'panelKey',keys:a.keys,text:a.text,human:!!a.human,id:a.id}),peek:a=>({action:'panelPeek',x:a.x,y:a.y,id:a.id}),
    click_at:a=>({action:'panelClickAt',x:a.x,y:a.y,expect:a.expect,expectURL:a.expect_url,direct:!!a.direct,id:a.id}),
    hover:a=>({action:'panelHover',x:a.x,y:a.y,id:a.id}),shot:a=>({action:'panelShot',width:a.width,id:a.id}),
    wait:a=>({action:'panelWait',text:a.text,url:a.url,seconds:a.seconds,id:a.id}),find:a=>({action:'panelFind',text:a.text,id:a.id}),
    scroll_to:a=>({action:'panelScrollTo',ref:a.ref,text:a.text,id:a.id}),scroll_run:a=>({action:'panelScrollRun',rate:a.rate,id:a.id}),
    scroll_stop:a=>({action:'panelScrollStop',id:a.id}),zoom:a=>({action:'panelZoom',level:a.level,id:a.id}),
    select:a=>({action:'panelSelect',ref:a.ref,expect:a.expect,expectURL:a.expect_url,option:a.option,id:a.id}),
    note:a=>({action:'panelNote',text:a.text}),dom:a=>({action:'panelDom',selector:a.selector,id:a.id}),
    silence:a=>({action:'panelSilence',on:a.on,id:a.id}),hints:a=>({action:'panelHints',on:a.on,js:a.js,id:a.id}),
    ultra_key:a=>({action:'ultraKey',way:a.way,feed:a.feed}),
    // Smiski Island's message door (T073b): the room's newest look, steer
    // and fly, handed to the island's page the way the video controls ride
    // in with a media act. One way: id 0, and nothing waits for it.
    island:a=>({action:'panelMedia',verb:'status',seconds:0,id:0,
      script:`(window.island && window.island.take(${JSON.stringify(a.msg || {})}), {ok: true})`}),
    ultra_do:a=>({action:'ultraDo',verb:a.verb,feed:a.feed,id:a.id,script:`(\n${FEED}\n)(${JSON.stringify(a.verb)})`})};
  // Ultra scroll's like, comments, save and pause (tvos/feed.js) run inside
  // each feed. The app runs whatever script rides with the act, so this page
  // reads the file once and sends it with each press.
  let FEED='';
  fetch(new URL('feed.js',document.currentScript?.src || location.origin+'/tvos/'),{cache:'no-store'})
    .then(r=>r.ok?r.text():'').then(t=>{FEED=t.trim();}).catch(()=>{});
  // Ultra scroll's eye in each feed (tvos/ultra.js): where the video sits,
  // which video it is, a sheet over it. It rides with the grid, so a change
  // to it needs a push and no new build of the app.
  let ULTRA='';
  const ultraJs=fetch(new URL('ultra.js',document.currentScript?.src || location.origin+'/tvos/'),{cache:'no-store'})
    .then(r=>r.ok?r.text():'').then(t=>{ULTRA=t.trim();}).catch(()=>{});
  // The intercom and the effects (tvos/fx.js). This page always makes the
  // sound: it is ours, and it is there whatever app is open. With an app
  // over it, the app's page gets the same script to draw the picture, the
  // way the video controls ride in with a media act.
  let FX='';
  fetch(new URL('fx.js',document.currentScript?.src || location.origin+'/tvos/'),{cache:'no-store'})
    .then(r=>r.ok?r.text():'').then(t=>{FX=t.trim();}).catch(()=>{});
  // What the room's state says is on the TV now. An act can arrive in the
  // same state that opens the app, one step before panelUp says so.
  let appOn=false;
  function fx(a) {
    const spec=a.fx || {};
    if(!window.jarvisFx) return answer(a,false,{why:'the TV page has no effects script. Restart the Jarvis app on the Mini'});
    const {clip,...picture}=spec;
    const paint=()=>{if(panelUp && FX) native({action:'panelMedia',verb:'status',seconds:0,id:0,
      script:`${FX}\n;window.jarvisFx.run(${JSON.stringify({...picture,quiet:true})})`});};
    // An app that is only now opening gets a moment for its page to load.
    if(panelUp) paint();else if(appOn) setTimeout(paint,700);
    window.jarvisFx.start({...spec,draw:!appOn})
      .then(got=>answer(a,!!got.ok,got.ok?{now:'audio '+(got.audio || 'none')}:{why:got.why || 'the effect did not start'}));
  }
  // Stop: this page ends its picture and every sound, and the open app's
  // page ends the picture it was drawing and lets its own sound back up.
  function fxStop(a) {
    if(panelUp && FX) native({action:'panelMedia',verb:'status',seconds:0,id:0,
      script:`${FX}\n;window.jarvisFx.stop()`});
    try {window.jarvisFx?.stop?.();} catch(e) {return answer(a,false,{why:String(e && e.message || e).slice(0,120)});}
    // `running` is read from the page after the stop, not assumed.
    answer(a,true,{now:'stopped',running:(window.jarvisFx?.status?.().layers || 0)>0});
  }
  // The launcher's own acts answer on the same channel the panel's do, so a
  // caller waiting on an act never waits for nothing.
  const answer=(a,ok,extra={})=>{if(a.id) fetch('/stage/act-result',{method:'POST',headers:{'Content-Type':'application/json',...(TOKEN?{Authorization:'Bearer '+TOKEN}:{})},
    body:JSON.stringify({id:a.id,ok,...extra})}).catch(()=>{});};
  function act(a) {
    const tv=window.tvos || {};
    if(a.do==='tvos_key') {tv.key?.(a.key);return answer(a,true);}
    if(a.do==='tvos_click') {const label=tv.click?.(a.x,a.y) || '';return answer(a,true,{clicked:label});}
    if(a.do==='tvos_standby') {tv.standby?.();return answer(a,true);}
    if(a.do==='tvos_fx') return fx(a);
    if(a.do==='tvos_fx_stop') return fxStop(a);
    if(a.do==='ultra_do' && !FEED) return answer(a,false,{why:'The feed buttons are still loading.'});
    if(a.do==='tvos_theme') {const t=tv.theme?.(a.step);return answer(a,!!t,t?{theme:t}:{why:'Go to the home screen first.'});}
    const make=PANEL[a.do];if(make) native(make(a));
  }

  // --- marks: only the native kind survives the old stage ------------------
  let lastMark=0;
  const mark=m=>{if(m.strokes || m.objects) return;native({action:'doodle',...m});};

  // --- the panel ----------------------------------------------------------
  // Keyed on when it was asked for, not only on what: the page navigates on
  // its own, so a repeat request for the same address must read as new.
  // Ultra scroll rides on the panel's state (its lease, its wake, its way
  // home) with `ultra` in the payload; the app draws a grid of feeds instead.
  // A move is the opposite case: the same address, asked for at the same
  // time, in a new place. The app is told to move the panel and is given no
  // address, because the page is wherever the person took it by now, and an
  // address would load over that (HBO Max went back to its Home, 2026-10-04).
  let panelUp=false,ultraUp=false,lastSig='',lastAsk='';
  function syncPanel(s) {
    const p=s.payload || {};
    const ultra=s.kind==='panel' && p.ultra;
    if(!ultra && ultraUp) {native({action:'ultraHide'});ultraUp=false;}
    if(s.kind!=='panel') {if(panelUp) {native({action:'panelHide'});panelUp=false;}lastSig='';return;}
    const sig=JSON.stringify(p)+'|'+s.at;if(sig===lastSig) return;lastSig=sig;
    if(ultra) {
      const go=()=>native({action:'ultra',src:p.src || '',count:ultra.count || 1,script:ULTRA});
      go();
      // A grid asked for before ultra.js arrived is told again with it. The
      // same count twice changes nothing on screen.
      if(!ULTRA) ultraJs.then(()=>{if(ULTRA && ultraUp && lastSig===sig) go();});
      ultraUp=true;panelUp=false;return;
    }
    const src=p.src || p.url || '',ask=src+'|'+s.at;
    const place={size:p.size || 'card',at:p.at,x:p.x,y:p.y,w:p.w,h:p.h};
    native(panelUp && ask===lastAsk?{action:'panelMove',...place}:{action:'panel',src,...place});
    lastAsk=ask;panelUp=true;
  }

  // The remote's pointer rides in the state (where it is now), not in an
  // act. The app draws the dot itself; the page only moves its highlight
  // to whatever the pointer rests on while no app covers the launcher.
  let pointerSeen=0;
  function pointer(p) {
    if(!p || p.n===pointerSeen) return;
    pointerSeen=p.n;
    window.tvos?.point?.(p.x,p.y,{draw:!NATIVE});
  }

  let lastVersion=0,fed=false,acked='';
  function dispatch(s) {
    try {
      if(!s || typeof s!=='object') return;
      lastVersion=s.version || lastVersion;
      if(s.mark && s.mark.id!==lastMark) {lastMark=s.mark.id;mark(s.mark);}
      if(s.kind!=='panel') pointer(s.pointer);
      appOn=s.kind==='panel';
      const acts=s.acts && s.acts.length?s.acts:(s.act?[s.act]:[]);
      // The room restarted: its ids begin again at one, under a new epoch.
      const epoch=acts.length?(acts[acts.length-1].epoch || ''):'';
      if(epoch && epoch!==lastEpoch) remember(epoch,0);
      else if(!epoch && acts.length && acts[acts.length-1].id<lastAct) lastAct=0;
      for(const a of acts) if(a.id>lastAct) {remember(epoch,a.id);act(a);}
      syncPanel(s);
      window.tvos?.stage?.(s);
      // Prove what was drawn, so the room's report is a checked fact.
      const screen=s.kind==='panel'?'panel':s.kind==='black'?'dark':s.kind==='morning'?'morning':'launcher';
      const sig=s.version+'|'+screen;
      if(sig!==acked) {acked=sig;fetch('/stage/ack',{method:'POST',headers:{'Content-Type':'application/json',...(TOKEN?{Authorization:'Bearer '+TOKEN}:{})},
        body:JSON.stringify({version:s.version,kind:s.kind,screen,about:'tvos launcher',source:'tvos'})}).catch(()=>{});}
    } catch(e) {trouble('dispatch',e);}
  }
  window.burseState=s=>{fed=true;dispatch(s);};

  // Outside the app (a laptop browser, the scratch server) nothing pushes
  // state in, so the page long-polls for itself.
  async function poll() {
    for(;;) {
      try {
        const r=await fetch(`/tv/state?since=${lastVersion}&wait=25`,{headers:TOKEN?{Authorization:'Bearer '+TOKEN}:{},cache:'no-store'});
        dispatch(await r.json());
      } catch {await new Promise(r=>setTimeout(r,2000));}
    }
  }
  if(!NATIVE) poll();
  else setTimeout(()=>{if(!fed) {trouble('feed','no state from the app after 8s; polling from the page');poll();}},8000);
})();
