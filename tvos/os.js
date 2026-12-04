// Jarvis TV OS: the TV home screen and the phone remote, for both rooms.
//
// Each room's server fills four attributes on <body>: data-api (where its
// /catalog, /status, /actions, /command and /weather live), data-room,
// data-pairing ("1" when the phone pairs with a code, as in the living room)
// and data-token (the bedroom's bearer token; empty where a cookie does it).
// Everything a room can or cannot do arrives as `features` in its status, so
// this file never asks which room it is in.
(() => {
  'use strict';
  const $=selector=>document.querySelector(selector);
  const $$=selector=>[...document.querySelectorAll(selector)];
  // A small element builder. Styles go through the CSSOM, which the living
  // room's Content-Security-Policy allows where a style attribute is not.
  const el=(tag,props={},...kids)=> {
    const node=document.createElement(tag);
    for(const [k,v] of Object.entries(props)) {
      if(k==='class') node.className=v;
      else if(k==='data') Object.assign(node.dataset,v);
      else if(k.startsWith('on')) node.addEventListener(k.slice(2),v);
      else if(k==='style') for(const [p,val] of Object.entries(v)) node.style.setProperty(p,val);
      else if(v!==false && v!=null) node.setAttribute(k,v===true?'':v);
    }
    node.append(...kids.filter(k=>k!=null));return node;
  };
  // WebKit only matches :focus while its window has the keyboard, and the
  // bedroom's panel often does not. The highlight follows a class instead.
  const focusOn=(node,byPointer=false)=> {
    if(!node) return;
    node.focus({preventScroll:true});
    for(const n of document.querySelectorAll('.is-focus')) if(n!==node) n.classList.remove('is-focus');
    node.classList.add('is-focus');
    if(node.dataset.service && node.classList.contains('small') && $('#more-caption')) caption(node.getAttribute('aria-label').replace(/^Open /,''));
    if(node.closest?.('#screen-home')) homeFocused?.(node,byPointer);
  };
  // Set by the TV half below: the home row slides and its label follows.
  let homeFocused=null;

  // ------------------------------------------------------------ motion
  // Every animation here runs once and ends: nothing loops, so an idle
  // screen lets the compositor sleep. Only transform and opacity move.
  // Each helper cancels the run it replaces, so a fast double press never
  // leaves a screen half faded: a cancelled animation drops back to the
  // element's own style, which is the finished state.
  const EASE='cubic-bezier(.2,.8,.2,1)';
  const calm=()=>matchMedia('(prefers-reduced-motion: reduce)').matches;
  const canAnimate=node=>Boolean(node && node.animate && !document.hidden);
  const running=new WeakMap();
  // One animation per element and job; a new one replaces the old.
  function play(node,job,frames,opts) {
    if(!canAnimate(node)) return null;
    const jobs=running.get(node) || {};running.set(node,jobs);
    jobs[job]?.cancel();
    const a=node.animate(frames,{easing:EASE,...opts});jobs[job]=a;
    a.finished.catch(()=>{});
    return a;
  }
  // Show or hide with a fade. The element is really hidden only once the
  // fade ends, and a show during a hide takes it straight back.
  function fade(node,show,inMs=360,outMs=200,lift=8) {
    if(!node) return;
    const leaving=node.classList.contains('is-leaving');
    if(show===(!node.hidden && !leaving)) return;
    if(show) {
      node.classList.remove('is-leaving');node.hidden=false;
      play(node,'fade',[{opacity:0,transform:calm() || !lift?'none':`translateY(${lift}px)`},{opacity:1,transform:'none'}],{duration:inMs});
      return;
    }
    if(!canAnimate(node)) {node.classList.remove('is-leaving');node.hidden=true;return;}
    node.classList.add('is-leaving');
    // Start from where it is now, so a hide during a show does not flash.
    const from=Number(getComputedStyle(node).opacity) || 0;
    const a=play(node,'fade',[{opacity:from},{opacity:0}],{duration:outMs,fill:'forwards'});
    const done=()=>{if(running.get(node)?.fade===a) {node.hidden=true;node.classList.remove('is-leaving');a.cancel();}};
    a.finished.then(done,()=>{});
    // A page that stops drawing (a covered window) never finishes the
    // animation, so a timer makes sure the element really goes.
    setTimeout(done,outMs+150);
  }
  // A short text that changes in place (the More services caption, the
  // toast): the new words rise into place.
  function swapText(node,text) {
    if(!node || node.textContent===text) return;
    node.textContent=text;
    if(text) play(node,'text',[{opacity:0,transform:calm()?'none':'translateY(6px)'},{opacity:1,transform:'none'}],{duration:220});
  }
  const caption=text=>swapText($('#more-caption'),text);
  // A press: the thing pressed dips and comes back, so Select feels heard
  // even when the TV takes a second to answer.
  function press(node) {
    if(!node || calm() || !canAnimate(node)) return;
    // Dip from the thing's own resting size (a focused key sits at 106%),
    // so it never jumps to 100% first and back to 106% after.
    const base=getComputedStyle(node).transform;
    const at=base && base!=='none'?base:'';
    play(node,'press',[{transform:at || 'none'},{transform:(at+' scale(.96)').trim(),offset:.35},{transform:at || 'none'}],{duration:220});
  }
  // A screen's parts arrive in order, each a beat after the last: the clock,
  // the chips or the heading, then the tiles or cards. Capped, so a long list does not
  // keep the screen moving.
  const PARTS={home:['.mn-top','#chips:not([hidden])','.mn-label','#tv-row>.tile'],
    lights:['.page-top','.lights-head','.looks:not([hidden])','.light-card-tv'],
    more:['.page-top','.more-head','.more-group','.more-caption']};
  let arrivals=[];
  function arrive(name,delay=0) {
    for(const a of arrivals) a.cancel();arrivals=[];
    const screen=$(`.screen[data-screen="${name}"]`);if(!canAnimate(screen)) return;
    const quiet=calm();
    const nodes=(PARTS[name] || []).flatMap(sel=>[...screen.querySelectorAll(sel)]).slice(0,14);
    // Short rises and a tight stagger: the last part lands about 0.6 s
    // after the press, so the screen never feels like it is waiting.
    nodes.forEach((node,i)=> {
      const from=quiet?'none':node.matches('.mn-top')?'translateX(-24px)':'translateY(16px)';
      const a=node.animate([{opacity:0,transform:from},{opacity:1,transform:'none'}],
        {duration:quiet?180:380,delay:delay+(quiet?0:Math.min(i,8)*28),easing:EASE,fill:'backwards'});
      a.finished.catch(()=>{});arrivals.push(a);
    });
  }
  const body=document.body;
  const tv=body.dataset.view==='tv';
  const filled=value=>value && !value.startsWith('__');
  const API=filled(body.dataset.api)?body.dataset.api:'/api';
  const TOKEN=filled(body.dataset.token)?body.dataset.token:'';
  const PAIRING=body.dataset.pairing==='1';
  const ROOM=filled(body.dataset.room)?body.dataset.room:'';
  // One remote, two rooms. The Mini serves this page for either room; the
  // living room's copy talks to the P3 through the Mini's gateway. On the
  // wifi the pages need the token in their address; through the public
  // door the Google login is the key and the token stays out of the URL.
  const PUBLIC=location.hostname==='jarvis.leveragedxlabs.com';
  const withToken=url=>(TOKEN && !PUBLIC)?url+(url.includes('?')?'&':'?')+'token='+encodeURIComponent(TOKEN):url;
  const picker=$('#house-room');
  if(picker) {
    picker.value=/living/i.test(ROOM)?'livingroom':'bedroom';
    picker.addEventListener('change',event=>location.assign(withToken(event.target.value==='livingroom'?'/remote?room=livingroom':'/remote')));
  }
  if($('#jarvis-home')) $('#jarvis-home').href=withToken('/app');
  const SWATCHES=['ffa757','fffce1','ff7a00','00dcff','6020ff'];
  let connected=false,busy=false,queue=[],polling=false,lastTitle='',features=new Set(),catalog=[],groups=[],recent=[],resume={},sleepAt=null,currentApp=null,lights=[],looks=[],scene=null;
  // The shared screensaver (tvos/standby.js), made once the TV page starts.
  let saver=null;

  let toastTimer=0;
  const feedback=(text,error=false)=> {
    const node=$('#feedback');if(!node)return;
    // On the TV the toast rises in; the same words twice still show as new.
    // It fades away a moment later, so the home screen stays clean.
    if(tv) {
      node.textContent='';swapText(node,text || '');
      clearTimeout(toastTimer);
      if(text) toastTimer=setTimeout(()=> {
        const a=play(node,'text',[{opacity:1},{opacity:0}],{duration:200,fill:'forwards'});
        const clear=()=>{if(node.textContent===text) node.textContent='';a?.cancel();};
        if(a) a.finished.then(clear,()=>{});else clear();
      },error?6000:2400);
    } else node.textContent=text || '';
    node.classList.toggle('error',error);
  };

  async function api(path,payload) {
    const headers={};
    if(payload!==undefined) Object.assign(headers,{'Content-Type':'application/json','X-Jarvis-Remote':'1'});
    if(TOKEN) headers.Authorization='Bearer '+TOKEN;
    const slow=path.startsWith('/lights') || path==='/command' || path==='/actions';
    const response=await fetch(API+path,{method:payload===undefined?'GET':'POST',credentials:'same-origin',cache:'no-store',headers,
      body:payload===undefined?undefined:JSON.stringify(payload),signal:AbortSignal.timeout(slow?30000:10000)});
    let result={};try {result=await response.json();} catch {}
    if(!response.ok || result.ok===false) {
      if(response.status===401 && path!=='/pair') pairingNeeded();
      throw new Error(result.error || result.why || 'The TV did not accept that.');
    }
    return result;
  }

  function pairingNeeded() {
    connected=false;queue=[];
    if(!tv && PAIRING) {$('#pair-panel').hidden=false;$('#controls').hidden=true;$('#controls').disabled=true;$('#unpair').hidden=true;}
    setConnection(PAIRING?'Pair your phone with the TV.':'Sign in to Jarvis again.',false);
  }

  // -------------------------------------------------- sending, in order
  // Pointer moves arrive at 60 a second; they are merged while one request
  // is in flight, so a slow TV never builds a backlog of stale movement.
  async function flush() {
    if(busy || !queue.length || !connected) return;
    busy=true;const actions=queue.splice(0,32);
    try {const result=await api('/actions',{actions});if(actions.some(a=>!['move','scroll'].includes(a.type))) feedback(result.message || result.say || 'Sent.');}
    catch(error) {queue=[];feedback(error.message,true);status();}
    finally {busy=false;if(queue.length) setTimeout(flush,0);}
  }
  function send(action) {
    if(!connected) {feedback('The TV is not connected yet.',true);return;}
    const last=queue[queue.length-1];
    if(['move','scroll'].includes(action.type) && last?.type===action.type && Math.abs(last.dx+action.dx)<=2000 && Math.abs(last.dy+action.dy)<=2000) {last.dx+=action.dx;last.dy+=action.dy;}
    else if(queue.length<32) queue.push(action);
    else {feedback('Catching up. Try again in a moment.',true);return;}
    // Pointer moves wait 30 ms to be joined into one; anything else goes now.
    if(!busy) setTimeout(flush,['move','scroll'].includes(action.type)?30:0);
  }
  async function ordered(path,payload) {
    while(busy || queue.length) {await flush();await new Promise(resolve=>setTimeout(resolve,30));}
    busy=true;
    try {return await api(path,payload);} finally {busy=false;if(queue.length) setTimeout(flush,0);}
  }

  // ------------------------------------------------------------ status
  const appById=id=>catalog.find(app=>app.id===id);
  const paint=(node,app)=> {node.style.setProperty('--c',app.color || '#222');node.style.setProperty('--k',app.ink || '#fffce1');};
  function setConnection(text,ok) {
    const line=$('#connection');if(!line) return;
    line.textContent=text;
    if(tv) fade(line,!(ok || !text));
    else line.classList.toggle('quiet',ok);
    const dot=$('#alive');if(dot) {dot.classList.toggle('up',ok);dot.classList.toggle('bad',!ok);}
  }
  async function status() {
    if(polling) return;polling=true;
    try {
      const state=await api('/status');
      connected=Boolean(state.connected);
      features=new Set(state.features || []);
      for(const node of $$('[data-needs]')) node.hidden=!features.has(node.dataset.needs);
      // The living room calls its screensaver "standby"; one button serves both.
      for(const node of $$('[data-action="ambient"]')) node.hidden=!(features.has('ambient') || features.has('standby'));
      if(!tv) {
        if(PAIRING) $('#pair-panel').hidden=true;
        $('#controls').hidden=false;$('#controls').disabled=false;$('#unpair').hidden=!PAIRING;
        $('#rc-device').textContent=state.device || '';
      }
      ready();
      currentApp=state.connected?state.app || null:null;
      const app=appById(currentApp);
      const now=state.connected?(app?app.name+(state.title && state.title!==app.name?' · '+state.title:''):(state.title || 'Home')):(state.why || 'P3 is online. Start Jarvis on its Windows desktop.');
      setConnection(now,connected);
      const fresh=JSON.stringify([state.recent || [],state.resume || {}]);
      if(fresh!==JSON.stringify([recent,resume])) {recent=state.recent || [];resume=state.resume || {};renderRow();}
      sleepAt=state.sleep_at || null;renderSleep();
      if(tv) {
        fade($('#tv-now'),Boolean(app));
        if(app) $('#tv-now-title').textContent=now;
        renderHint();
        if(features.has('lights') && !lights.length) loadLights();
        if(features.has('looks') && !looks.length) loadLooks();
        if(features.has('standby') && !extrasAt) loadExtras(true);
        if(connected && !inStage()) focusFirst();
      } else {
        for(const key of $$('.app-key')) key.classList.toggle('live',key.dataset.service===currentApp);
      }
      if(state.title!==lastTitle) {lastTitle=state.title;queue=[];}
    } catch(error) {
      connected=false;ready();
      if(!PAIRING || $('#pair-panel')?.hidden!==false) setConnection(tv?'':'TV unreachable. Check the Wi-Fi, then Reconnect.',false);
    } finally {polling=false;}
  }
  function ready() {
    for(const node of $$('[data-key],[data-action],[data-tv],[data-input],[data-sleep],.app-key,.tile:not(.more-tile),#keyboard-form input,#keyboard-form button,#sensitivity,.ask-field')) node.disabled=!connected;
  }
  // "Sleep · 24 min left" while a timer runs; the matching button is lit.
  function renderSleep() {
    const label=$('#sleep-label');if(!label) return;
    const left=sleepAt?Math.max(0,Math.round((sleepAt*1000-Date.now())/60000)):0;
    label.textContent=sleepAt?`Sleep · ${left} min left`:'Sleep';
    // The lit button is the one nearest the time left, or Off.
    const options=$$('[data-sleep]').map(b=>Number(b.dataset.sleep)).filter(Boolean);
    const lit=sleepAt?options.reduce((best,n)=>Math.abs(n-left)<Math.abs(best-left)?n:best,options[0] || 0):0;
    for(const b of $$('[data-sleep]')) b.setAttribute('aria-pressed',String(Number(b.dataset.sleep)===lit));
  }

  async function loadCatalog() {
    const result=await api('/catalog');
    catalog=result.services || [];groups=result.groups || [{id:'main',name:'Apps'}];
    if(tv) renderTv(); else renderApps();
  }

  // ===================================================== the TV screen
  // Drawn at 1920x1080 and scaled to the screen, the way a TV OS lays out.
  const stage=$('#stage');
  function fit() {
    if(!stage) return;
    const s=Math.min(innerWidth/1920,innerHeight/1080);
    stage.style.transform=`translate(${(innerWidth-1920*s)/2}px,${(innerHeight-1080*s)/2}px) scale(${s})`;
  }
  const inStage=()=>Boolean(stage && $('.screen:not([hidden]) .focusable.is-focus'));
  const screenNow=()=>$$('.screen').find(s=>!s.hidden);
  function focusFirst() {
    const s=screenNow();
    if(s?.dataset.screen==='home' && rowTiles().length) return focusRow(rowAt);
    focusOn(s?.querySelector('.tile.focusable:not([disabled])') || s?.querySelector('.focusable:not([disabled])'));
  }
  // Home is the top; lights and More services sit one step in.
  const DEPTH={home:0,lights:1,more:1};
  let shownScreen=null,segue=null;
  // True while an app's panel is open over the launcher (see rest()).
  let panelUp=false;
  function showScreen() {
    const want=(location.hash || '#home').slice(1);
    const name=want==='more' || (want==='lights' && features.has('lights'))?want:'home';
    const from=shownScreen;shownScreen=name;
    const swap=()=> {
      for(const s of $$('.screen')) s.hidden=s.dataset.screen!==name;
      underRun();
      if(name==='lights') renderLightCards();
      focusFirst();
    };
    if(!from || from===name) return swap();
    // A segue: going in, the old screen falls back and the new one comes
    // forward; going back, the reverse. The browser's view transition draws
    // the crossfade where it has one; the new screen's parts arrive in
    // order either way. A second press while one runs skips it to the end.
    const root=document.documentElement;
    root.dataset.segue=(DEPTH[name] ?? 1)<(DEPTH[from] ?? 1)?'back':'in';
    let swapped=false;
    const go=()=>{if(swapped) return;swapped=true;swap();arrive(name);};
    // No view transition while an app or the screensaver covers the
    // launcher: nobody sees it, and a page that is not drawing would hold
    // the swap back until it draws again.
    if(!document.startViewTransition || document.hidden || panelUp || standbyOn) {go();delete root.dataset.segue;return;}
    try {segue?.skipTransition();} catch {}
    let t;
    try {t=document.startViewTransition(go);} catch {go();delete root.dataset.segue;return;}
    segue=t;
    // The browser swaps the screen on its next frame. If that frame never
    // comes, skip the transition, which swaps the screen right away.
    setTimeout(()=>{if(!swapped) try {t.skipTransition();} catch {go();}},300);
    t.ready.catch(()=>{});
    t.finished.catch(()=>{}).finally(()=>{if(segue===t) {segue=null;delete root.dataset.segue;}});
  }
  // A tile: `row` on the home screen, `small` in More services. A tile in
  // the row for an app watched lately opens where it was left (resume).
  function tile(app,kind,again=false) {
    const logo=el('img',{class:'skin-brand',src:app.logo || '/tvos/logos/'+encodeURIComponent(app.id)+'.svg',alt:'',onerror:()=>logo.replaceWith(el('span',{class:'word skin-brand'},app.name))});
    const face=el('span',{class:'face'},logo,again && resume[app.id]?el('span',{class:'badge'},'Resume'):null);
    const node=el('button',{type:'button',class:'tile focusable '+kind,data:{service:app.id,...(again?{again:'1'}:{})},'aria-label':'Open '+app.name,
      onclick:()=>send({type:'launch',service:app.id,...(again?{resume:true}:{})}),onmouseenter:()=>focusOn(node,true),
      onfocus:()=>{if(kind==='small') caption(app.name);}},face);
    paint(face,app);
    // The tile wears the theme under the home screen (tvos/skins.js): its
    // logo in one colour, painted in the theme's ink. An app with a logo of
    // its own (app.logo) keeps it.
    if(!app.logo) window.JarvisSkins?.dress(face,app.id,'/tvos/logos/marks/');
    return node;
  }
  // The look of the theme that shows under the home screen, or of the
  // screensaver while it is up, so the tiles match it the moment it goes.
  // The photos, and anything else with no look, keep the brand tiles.
  // A new layout moves the row, so it slides again to keep the highlight in view.
  const wearSkin=()=> {
    const root=document.documentElement,was=root.dataset.skinFor;
    window.JarvisSkins?.wear(root,saver?.where?.()?.scene);
    if(root.dataset.skinFor!==was) slideRow(rowAt);
  };
  function renderTv() {
    const main=catalog.filter(a=>a.group==='main');
    const first=!$('#tv-row').children.length;
    renderRow();
    // The first time the apps arrive, the home screen builds itself in.
    if(first && !$('#screen-home').hidden) arrive('home');
    const box=$('#more-groups');box.replaceChildren();
    // A main app past the first nine still has a home: More services.
    const sets=[...(main.length>9?[{name:'More apps',apps:main.slice(9)}]:[]),
      ...groups.filter(g=>g.id!=='main').map(g=>({name:g.name,apps:catalog.filter(a=>a.group===g.id)}))];
    for(const g of sets) if(g.apps.length)
      box.append(el('div',{class:'more-group'},el('span',{class:'eyebrow'},g.name),el('div',{class:'more-row'},...g.apps.map(a=>tile(a,'small')))));
    ready();focusFirst();
  }

  // ------------------------------------------------- the home row
  // One row along the bottom: the apps watched lately first (they open
  // where they were left, the old Continue list), then the nine main apps,
  // then More services. Left and right walk it, and it slides so the
  // highlight stays near the third place.
  const STEP=280,ROW_VIEW=1920-96*2;
  // rowMoved: somebody has walked the row, so a reorder keeps their place.
  let rowAt=0,rowShift=0,chipAt=0,rowMoved=false;
  const rowTiles=()=>$$('#tv-row>.tile');
  function renderRow() {
    const track=$('#tv-row');if(!tv || !track || !catalog.length) return;
    const was=rowTiles()[rowAt]?.dataset.service;
    const inRow=Boolean($('#tv-row .is-focus'));
    const again=recent.map(appById).filter(Boolean).slice(0,4);
    const main=catalog.filter(a=>a.group==='main').slice(0,9).filter(a=>!again.includes(a));
    // A tile already in the row is kept, not made again. A new tile draws
    // its logo afresh, and the list of what was watched changes each time
    // an app closes: the whole row was made again a few seconds after every
    // Home press, and it flickered (Chris, 2026-10-05). A row that is
    // already these tiles in this order is not touched at all, and in one
    // that changed, a tile that stays is not taken out and put back.
    const old=new Map(rowTiles().map(n=>[n.dataset.key,n]));
    const keep=(key,make)=>{const n=old.get(key) || make();n.dataset.key=key;return n;};
    const next=[...again.map(a=>keep(`again:${a.id}:${resume[a.id]?1:0}`,()=>tile(a,'row',true))),
      ...main.map(a=>keep('app:'+a.id,()=>tile(a,'row'))),
      keep('more',()=> {
        const more=el('button',{type:'button',class:'tile focusable row more-tile',data:{go:'more',service:'more'},'aria-label':'More services',
          onmouseenter:()=>focusOn(more,true)},el('span',{class:'face'},'More services'));
        return more;
      })];
    const staying=new Set(next);
    for(const n of [...track.children]) if(!staying.has(n)) n.remove();
    next.forEach((n,i)=>{if(track.children[i]!==n) track.insertBefore(n,track.children[i] || null);});
    // The highlight stays on the same app when the row reorders, once
    // somebody has moved it. Before that it sits on the first app.
    const at=rowMoved?rowTiles().findIndex(t=>t.dataset.service===was):0;
    rowAt=at>=0?at:Math.min(rowAt,rowTiles().length-1);
    if(inRow && !$('#screen-home').hidden) focusRow(rowAt);else slideRow(rowAt);
    // The name under the row may be a new title for the same tile.
    if($('#screen-home .is-focus')) renderLabel();
    ready();
  }
  // How far the row slides for the tile at i. A tile reached with the
  // pointer moves the row only when it is partly off the screen, so the
  // row never slides out from under a pointer that is resting on it.
  function slideRow(i,byPointer=false) {
    // The theme's layout may change the tile's size and the row's length
    // (tvos/skins.js, row); with no theme worn these are STEP and ROW_VIEW.
    const r=window.JarvisSkins?.row?.() || {step:STEP,view:ROW_VIEW,w:256,lead:2};
    const n=rowTiles().length,max=Math.max(0,n*r.step-(r.step-r.w)-r.view+48);
    let shift=Math.max(0,Math.min((i-r.lead)*r.step,max));
    if(byPointer) {
      const x=i*r.step-rowShift;
      shift=x<0?Math.max(0,i*r.step):x+r.w>r.view?Math.min(max,i*r.step+r.w-r.view):rowShift;
    }
    rowShift=shift;
    const track=$('#tv-row');if(track) track.style.transform=shift?`translateX(${-shift}px)`:'';
  }
  function focusRow(i) {
    const list=rowTiles();if(!list.length) return;
    focusOn(list[Math.max(0,Math.min(i,list.length-1))]);
  }
  // Called by focusOn for anything on the home screen.
  homeFocused=(node,byPointer)=> {
    const list=rowTiles(),i=list.indexOf(node);
    if(i>=0) {if(i!==rowAt || byPointer) rowMoved=true;rowAt=i;slideRow(i,byPointer);}
    const chips=$$('#chips .chip'),c=chips.indexOf(node);
    if(c>=0) chipAt=c;
    renderLabel(node);
  };
  function renderLabel(node=$('#screen-home .is-focus')) {
    const name=$('#mn-name');if(!name) return;
    const app=node?.dataset.service?appById(node.dataset.service):null;
    const light=node?.dataset.light?lights.find(l=>l.name===node.dataset.light):null;
    if(app) name.replaceChildren(app.name,node.dataset.again && resume[app.id]?.title?el('small',{},' · '+resume[app.id].title):'');
    else if(light) name.replaceChildren(title(light),el('small',{},' · '+lightLabel(light)));
    else name.textContent=node?.dataset.service==='more'?'More services':node?.dataset.go==='lights'?'Lights':'';
    renderHint(node);
  }
  // The keys that work from where the highlight is.
  function renderHint(node=$('#screen-home .is-focus')) {
    const hint=$('#mn-hint');if(!hint) return;
    const saver=features.has('standby');
    hint.textContent=node?.closest('#chips')?(node.dataset.go?'Enter for all lights · Down for apps':'Enter to switch · Down for apps')
      :[features.has('lights')?'Up for lights':'',saver?'Back for screensaver':''].filter(Boolean).join(' · ');
  }
  // The home screen's own keys. True when the key was used here.
  function homeKey(name) {
    if(screenNow()?.dataset.screen!=='home') return false;
    const cur=$('#screen-home .is-focus'),chips=$$('#chips:not([hidden]) .chip:not([disabled])');
    const inChips=Boolean(cur?.closest('#chips'));
    if(name==='left' || name==='right') {
      const d=name==='right'?1:-1;
      if(inChips) {const i=chips.indexOf(cur);focusOn(chips[Math.max(0,Math.min(i+d,chips.length-1))]);}
      else focusRow(cur?rowAt+d:rowAt);
      return true;
    }
    if(name==='up') {if(!inChips && chips.length) focusOn(chips[Math.min(chipAt,chips.length-1)]);return true;}
    if(name==='down' || name==='back' || name==='escape' || name==='backspace') {
      if(inChips) focusRow(rowAt);
      else {lastActive=0;startStandby(true);}
      return true;
    }
    return false;
  }

  // Spatial navigation: the arrow keys move to the nearest focusable thing
  // in that direction, the way every TV OS does. The pointer lands on the
  // same state, because hovering a tile focuses it.
  function moveFocus(dir) {
    const s=screenNow();if(!s) return;
    const items=$$('.focusable').filter(n=>s.contains(n) && !n.disabled && n.getClientRects().length && !n.closest('[hidden]'));
    const cur=$('.focusable.is-focus') || document.activeElement;
    if(!items.includes(cur)) return focusFirst();
    const a=cur.getBoundingClientRect(),ax=a.left+a.width/2,ay=a.top+a.height/2;
    let best=null,score=Infinity;
    for(const n of items) {
      if(n===cur) continue;
      const b=n.getBoundingClientRect(),bx=b.left+b.width/2,by=b.top+b.height/2;
      const along={left:ax-bx,right:bx-ax,up:ay-by,down:by-ay}[dir];
      const edge={left:a.left-b.right,right:b.left-a.right,up:a.top-b.bottom,down:b.top-a.bottom}[dir];
      if(along<=4 || edge<-Math.min(a.width,a.height)*.5) continue;
      const across=dir==='left'||dir==='right'?Math.abs(by-ay):Math.abs(bx-ax);
      const sc=Math.max(0,edge)+across*2.2;
      if(sc<score) {score=sc;best=n;}
    }
    focusOn(best);
  }

  // ------------------------------------------------------- the weather
  let weather=null;
  async function loadWeather() {
    try {weather=await api('/weather');} catch {weather=null;}
    renderWeather();
  }
  const cap=s=>s.charAt(0).toUpperCase()+s.slice(1);
  // The weather rides in the date line: "Thursday, October 2 · 61° Clear".
  function renderWeather() {
    const line=$('#tv-wx');if(!line) return;
    const w=weather && weather.ok!==false && weather.temp!=null?weather:null;
    line.textContent=w?` · ${Math.round(w.temp)}° ${cap((w.sky || '').toLowerCase())}`.trimEnd()+(w.low!=null?` · low ${Math.round(w.low)}°`:''):'';
    feedSaver();
  }
  // The night sky behind the home screen when there is no photo. Drawn once,
  // with a fixed pattern of stars, and it never moves.
  function drawSky() {
    const box=$('#mn-sky');if(!box || box.children.length) return;
    let seed=3;const r=()=>(seed=(seed*16807)%2147483647)/2147483647;
    for(let i=0;i<110;i++) {
      const size=r()<.15?3:r()<.5?2:1.4;
      box.append(el('i',{class:'mn-star',style:{left:(r()*100)+'%',top:(r()*78)+'%',width:size+'px',height:size+'px',opacity:(.3+r()*.7).toFixed(2)}}));
    }
    box.append(el('div',{class:'mn-moon'},el('i',{class:'halo'}),el('i',{class:'disc'}),el('i',{class:'c1'}),el('i',{class:'c2'})));
  }

  // -------------------------------------------------------- the clock
  function clock() {
    const n=new Date(),h=n.getHours(),m=String(n.getMinutes()).padStart(2,'0');
    const time=`${h%12 || 12}:${m}`,ampm=h<12?'AM':'PM',date=n.toLocaleDateString('en-US',{weekday:'long',month:'long',day:'numeric'});
    for(const node of $$('.js-time')) node.textContent=time;
    // The home clock is drawn in the screensaver's cells (tvos/standby.js),
    // so the big clock can grow out of it and shrink back onto it.
    const home=$('#tv-time');
    if(home) {if(window.JarvisStandby?.digits) JarvisStandby.digits(home,time);else home.textContent=time;}
    for(const node of $$('#tv-ampm,.js-ampm')) node.textContent=ampm;
    for(const node of $$('#tv-date,.js-date')) node.textContent=date;
  }

  // ------------------------------------------------------------ lights
  const isPlug=l=>!(l.supports || []).some(s=>/brightness/i.test(s));
  const canColour=l=>(l.supports || []).some(s=>/color/i.test(s));
  const short=name=>name.replace(/^living room\s*/i,'').replace(/^ikea/i,'IKEA').replace(/^./,c=>c.toUpperCase()) || name;
  // The bedroom names its lights ("Lamp", "TV backlight"); the living room's
  // device names read well enough once "living room" is taken off the front.
  const title=l=>l.label || short(l.name);
  const lightLabel=l=>l.reachable===false?'Not answering':l.on?(isPlug(l) || l.brightness==null?'On':l.brightness+'%'):'Off';
  let loadingLights=false,changingLights=false;
  async function loadLights() {
    if(!features.has('lights') || loadingLights || changingLights) return;
    if(!tv && $('[data-panel="room"]').hidden) return;
    loadingLights=true;
    try {
      const result=await api('/lights');
      if(!tv && $('#light-list').contains(document.activeElement) && document.activeElement.matches('input')) return;
      lights=result.lights || [];scene=result.scene || null;renderLooks();
      if(tv) {renderChips();feedSaver();if(screenNow()?.dataset.screen==='lights') renderLightCards();}
      else renderPhoneLights();
      const st=$('#light-status');if(st) st.textContent=lights.length?'':'No lights reported.';
    } catch(error) {const st=$('#light-status');if(st) st.textContent=error.message;if(!tv) $('#light-list').replaceChildren();}
    finally {loadingLights=false;}
  }
  async function setLight(patch) {
    if(changingLights) return;changingLights=true;
    const controls=$$('.room-panel button,.room-panel input,[data-light-all],.chip[data-light],.light-card-tv button');
    for(const item of controls) item.disabled=true;
    const focused=($('.focusable.is-focus') || document.activeElement)?.dataset?.focusKey;
    try {const result=await api('/lights/set',patch);feedback(result.message);}
    catch(error) {feedback(error.message,true);}
    finally {
      changingLights=false;for(const item of controls) item.disabled=false;
      await loadLights();
      if(focused) focusOn(document.querySelector(`[data-focus-key="${CSS.escape(focused)}"]`));
    }
  }
  // A look sets every light at once. The Mini owns what each one does, so
  // the remote only shows their names and says which one the room is in.
  let loadingLooks=false;
  async function loadLooks() {
    if(!features.has('looks') || loadingLooks) return;loadingLooks=true;
    try {looks=(await api('/looks')).looks || [];renderLooks();}
    catch(error) {feedback(error.message,true);}
    finally {loadingLooks=false;}
  }
  async function applyLook(name) {
    if(changingLights) return;changingLights=true;
    // Read the highlight before disabling: a disabled button loses focus.
    const focused=($('.focusable.is-focus') || document.activeElement)?.dataset?.focusKey;
    const controls=$$('.room-panel button,.room-panel input,[data-light-all],.chip[data-light],.light-card-tv button,.look-key');
    for(const item of controls) item.disabled=true;
    try {const result=await api('/looks/apply',{name});scene=name;feedback(result.message);}
    catch(error) {feedback(error.message,true);}
    finally {
      changingLights=false;for(const item of controls) item.disabled=false;
      await loadLights();
      if(focused) focusOn(document.querySelector(`[data-focus-key="${CSS.escape(focused)}"]`));
    }
  }
  function renderLooks() {
    const box=$('#look-list');if(!box) return;
    box.replaceChildren(...looks.map(l=>el('button',{type:'button',class:'look-key plain'+(tv?' focusable':''),'aria-pressed':String(scene===l.name),
      title:l.desc || '',data:{look:l.name,focusKey:'look:'+l.name},onclick:()=>applyLook(l.name)},l.label || l.name)));
  }
  // The home screen's chips: a dot in the light's own colour when it is on.
  function renderChips() {
    const list=$('#chip-list');if(!list) return;
    const had=$('#chips .is-focus')?.dataset.focusKey;
    list.replaceChildren(...lights.map(l=>el('button',{type:'button',class:'chip focusable'+(l.on?' on':'')+(l.reachable===false?' away':''),
      style:/^[0-9a-f]{6}$/i.test(l.color || '')?{'--lc':'#'+l.color}:{},data:{light:l.name,focusKey:'chip:'+l.name},
      'aria-label':title(l)+', '+lightLabel(l),onclick:()=>setLight({name:l.name,on:!l.on})},el('span',{class:'dot'}),title(l))));
    if(had) focusOn(document.querySelector(`[data-focus-key="${CSS.escape(had)}"]`));
    else if($('#screen-home .is-focus')) renderLabel();
  }
  function renderLightCards() {
    $('#lights-room').textContent=ROOM;
    $('#light-cards').replaceChildren(...lights.map(l=> {
      const colour='#'+(l.color || 'ffa757'),plug=isPlug(l),b=l.brightness || 0;
      const card=el('div',{class:'light-card-tv'+(l.on?' on':'')},
        el('div',{class:'lglow',style:{background:`radial-gradient(closest-side,${colour},transparent 75%)`,opacity:l.on?(plug?.4:(.25+b/180)).toFixed(2):'0'}}),
        el('button',{type:'button',class:'lc-head plain focusable',data:{focusKey:'card:'+l.name},onclick:()=>setLight({name:l.name,on:!l.on})},
          el('span',{class:'lc-name'},el('strong',{},title(l)),el('span',{},l.name)),el('span',{class:'switch-big'})),
        el('span',{class:'lc-big'},l.reachable===false?'—':l.on?(plug?'On':String(b)):'Off',l.on && !plug?el('small',{},'%'):null));
      if(plug) card.append(el('span',{class:'lc-plug'},'This lamp is on a smart plug, so it only turns on and off.'));
      else {
        const pct=(l.on?b:0)+'%';
        const bar=el('button',{type:'button',class:'lc-bar plain focusable',data:{focusKey:'bar:'+l.name,bar:l.name},'aria-label':'Brightness for '+l.name,
          onclick:event=>{if(!event.clientX) return;const r=bar.getBoundingClientRect();setLight({name:l.name,on:true,brightness:Math.max(1,Math.min(100,Math.round((event.clientX-r.left)/r.width*100)))});}},
          el('span',{class:'fill',style:{width:pct}}),el('span',{class:'thumb',style:{left:pct}}));
        const controls=el('div',{class:'lc-controls'},bar);
        if(canColour(l)) controls.append(el('div',{class:'lc-swatches'},el('span',{class:'eyebrow'},'Colour'),...SWATCHES.map(hex=>el('button',{type:'button',
          class:'swatch focusable'+((l.color || '').toLowerCase()===hex?' picked':''),style:{'--sw':'#'+hex},data:{focusKey:'sw:'+l.name+hex},'aria-label':'Colour '+hex,
          onclick:()=>setLight({name:l.name,on:true,color:hex})}))));
        card.append(controls);
      }
      return card;
    }));
    const s=screenNow();if(s?.dataset.screen==='lights' && !s.contains(document.activeElement)) focusFirst();
  }

  // ----------------------------------------------------------- standby
  // The screensaver is tvos/standby.js, which both TVs share: Widgets,
  // Photos and Clock. This page decides when it starts and stops, and hands
  // it the weather, the lights and the rest. Left and right switch its
  // views, up and down flip its card; any other key, the pointer or a click
  // wakes the TV and lands on the apps.
  const IDLE_MS=5*60*1000,EXTRAS_MS=60*1000,BACKDROP_MS=5*60*1000,PHOTO_MS=3*60*1000;
  // saverMovedAt: when the screensaver last started to come up or go away.
  const SAVER_MOVE_MS=3000;
  let lastActive=Date.now(),standbyOn=false,extras={},extrasAt=0,saverMovedAt=0;
  // Night's black screen. The screensaver draws above everything, so while
  // it is dark the screensaver closes and does not come back (Chris,
  // 2026-10-16: "so I can go to sleep without this bright TV facing me").
  let dark=false;
  // The morning screen is up (see `morning` below). It lies over the home
  // screen like Night's black frame, so the screensaver stays away too.
  let morningUp=false;
  function activity() {
    lastActive=Date.now();
    if(!standbyOn) return;
    // Waking: the picture dissolves off the home screen and the big clock
    // shrinks onto the home clock (tvos/standby.js runs all of it). Both
    // clocks say the same minute first, so no digit changes on the way.
    standbyOn=false;saverMovedAt=Date.now();clock();saver?.hide();wearSkin();focusFirst();sayStandby(true);
  }
  function startStandby(fresh=false) {
    if(dark || standbyOn || morningUp || !saver || !features.has('standby') || screenNow()?.dataset.screen!=='home') return;
    standbyOn=true;saverMovedAt=Date.now();clock();feedSaver();showPick(true);loadExtras(fresh);sayStandby(true);
  }
  // The phone remote shows its screensaver buttons while this is up, and
  // only this page knows, so it says when the screensaver comes and goes,
  // and once a minute while it shows (the Mini forgets a quiet page).
  // `fault`: a theme that stopped drawing (tvos/standby.js, the watchdog)
  // rides along, and the Mini keeps one row for it in var/theme_faults.jsonl.
  let standbySaidAt=0,saidView=null;
  function sayStandby(now=false,fault=null) {
    if(!tv || (!now && (!standbyOn || Date.now()-standbySaidAt<60000))) return;
    standbySaidAt=Date.now();
    const view=standbyOn?saver?.where?.()?.scene:null,under=saver?.under||null;saidView=view;
    api('/standby/state',{on:standbyOn,...(view?{view}:{}),...(under?{under}:{}),...(fault?{fault}:{})}).catch(()=>{});
    feedStrip();
  }
  // The strip behind the TV wears the theme's own picture while the
  // screensaver shows it (homectl/themelights.py, tvos/standby.js `edge`).
  // The Mini answers take:false when no theme's show plays (a dark room, a
  // show Chris started): the page stops and asks again a little later.
  let stripLayout=null,stripBusy=false,stripRestAt=0,stripAgain=0;
  async function feedStrip() {
    if(!saver?.edge) return;
    const view=standbyOn?saver.where?.()?.scene:null;
    if(!view || !/^\d\d-/.test(view) || Date.now()<stripRestAt) {saver.edge(null);return;}
    if(!stripLayout) {try {stripLayout=await api('/strip/layout');} catch {return;}}
    saver.edge(stripLayout);
  }
  function stripRest() {
    stripRestAt=Date.now()+5000;saver?.edge(null);
    clearTimeout(stripAgain);stripAgain=setTimeout(feedStrip,5100);
  }
  function stripFrame(strips) {
    if(stripBusy || !standbyOn) return;
    stripBusy=true;
    api('/standby/strip',{strips}).then(r=>{if(r.take===false) stripRest();}).catch(stripRest).finally(()=>{stripBusy=false;});
  }
  // The launcher rests (sinks back and dims, then holds still) while an app
  // covers it, and comes forward when the app is gone. The screensaver has
  // its own way in and out, and the wallpaper must not dim under it.
  const rest=()=>{stage?.classList.toggle('resting',panelUp);underRun();};
  // An app grows out of its tile to fill the screen the moment it opens,
  // and the TV app's own page comes in over that picture once it has drawn.
  // Home shrinks it back into the tile. Chris, 2026-12-04: "it just kind of
  // flicks on the screen ... a more elegant animation that signals the
  // change". The same move as the living room's (livingroom/public/app.js
  // launchSegue), from the phone or from this row alike. The picture is a
  // copy of the tile's face at the tile's own size, scaled up to the
  // screen, so the logo and the theme's look stay as they were.
  let grown=null;
  const GROW_EASE='cubic-bezier(.22,1,.36,1)';
  const calmMotion=matchMedia('(prefers-reduced-motion: reduce)');
  const siteOf=u=>{try {return new URL(u).hostname.replace(/^www\./,'');} catch {return '';}};
  function appAt(src) {
    const h=siteOf(src);
    if(!h) return null;
    return catalog.find(a=>[siteOf(a.url),...(a.hosts || [])].some(x=>x && (h===x || h.endsWith('.'+x)))) || null;
  }
  const faceFor=id=>$$(`.tile[data-service="${id}"]`).find(n=>n.getClientRects().length && !n.closest('[hidden]'))?.querySelector('.face');
  // Where a tile's face is, in the stage's own 1920 by 1080 units. `resting`
  // gives where it will be once the launcher comes forward (scale .965
  // about the middle, os.css).
  function faceBox(face,resting) {
    const st=stage.getBoundingClientRect(),r=face.getBoundingClientRect(),s=st.width/1920 || 1;
    let x=(r.left-st.left)/s,y=(r.top-st.top)/s,w=r.width/s,h=r.height/s;
    if(resting) {const k=1/.965;x=960+(x-960)*k;y=540+(y-540)*k;w*=k;h*=k;}
    return {x,y,w,h};
  }
  const tileAt=b=>({transform:`translate(${b.x}px,${b.y}px) scale(${b.w/1920})`,clipPath:`inset(0 round ${14*1920/b.w}px)`});
  function growApp(src) {
    dropGrown(true);
    const where=screenNow()?.dataset.screen;
    if(!stage || standbyOn || morningUp || dark || document.hidden || (where!=='home' && where!=='more')) return;
    const app=appAt(src),face=app && faceFor(app.id);
    if(!face || !face.offsetWidth) return;
    const box=faceBox(face,false),w=face.offsetWidth,h=face.offsetHeight;
    const copy=face.cloneNode(true);
    const inner=el('div',{class:'tile launch-inner '+(face.parentNode.classList.contains('small')?'small':'row')},copy);
    inner.style.cssText=`width:${w}px;height:${h}px;transform:scale(${1920/w},${1080/h})`;
    const cover=el('div',{class:'launch-cover','aria-hidden':'true'},inner);
    stage.append(cover);
    cover.animate(calmMotion.matches?[{opacity:0},{opacity:1}]:[tileAt(box),{transform:'none',clipPath:'inset(0 round 0px)'}],
      {duration:calmMotion.matches?160:420,easing:GROW_EASE,fill:'backwards'});
    grown={cover,id:app.id};
  }
  function dropGrown(instant=false) {
    const g=grown;
    if(!g) return;
    grown=null;
    g.cover.getAnimations().forEach(a=>a.cancel());
    const face=faceFor(g.id);
    if(instant || !face || standbyOn || document.hidden) {g.cover.remove();return;}
    const box=faceBox(face,stage.classList.contains('resting'));
    const a=g.cover.animate(calmMotion.matches?[{opacity:1},{opacity:0}]:
      [{transform:'none',clipPath:'inset(0 round 0px)',opacity:1},{...tileAt(box),opacity:1,offset:.85},{...tileAt(box),opacity:0}],
      {duration:calmMotion.matches?160:380,easing:GROW_EASE,fill:'forwards'});
    a.finished.catch(()=>{}).finally(()=>g.cover.remove());
  }
  // A theme runs under the home screen (standby.js, `rest`). It draws only
  // while the home screen is what shows: an app over it, the morning screen,
  // or the lights or More screen, stops it.
  const underRun=()=>saver?.pause?.(panelUp || morningUp || screenNow()?.dataset.screen!=='home');
  // Photos, music, headlines and the phone's wallpaper pick, from /standby.
  // At most once a minute while the screensaver shows, unless the phone has
  // just asked for it (`fresh`), and every five minutes otherwise, for the
  // home screen's wallpaper.
  async function loadExtras(fresh=false) {
    if(!fresh && Date.now()-extrasAt<(standbyOn?EXTRAS_MS:BACKDROP_MS)) return;
    extrasAt=Date.now();
    try {extras=await api('/standby');} catch {return;}
    feedSaver();showPick();showBackdrop();
  }
  // The home screen's wallpaper: the same picture the screensaver's photo
  // scene would show (the phone's pick, or its collection in turn, or the
  // shared pool). It holds still. A new one loads behind the old and fades
  // over it. With no photo, the still night sky shows through. It never
  // changes while the screensaver is coming up or going away: the picture
  // is dissolving over it then, and a second fade under the first read as
  // the home screen moving (Chris, 2026-10-05). It changes a moment later.
  let backdropSrc='',backdropFront=0;
  function showBackdrop() {
    const layers=$$('.mn-photo');if(layers.length<2) return;
    if(Date.now()-saverMovedAt<SAVER_MOVE_MS) return;
    // No photo behind the home screen any more: themes only (Chris,
    // 2026-11-06: "there should be no more backgrounds, it's just themes
    // nowadays"). The theme runs under it, or the still night sky.
    const src='';
    if(src===backdropSrc) return;
    backdropSrc=src;
    if(!src) {for(const l of layers) l.classList.remove('on');return;}
    const img=new Image();
    const put=()=> {
      if(backdropSrc!==src) return;  // a newer picture won
      // A picture that arrives in the middle of a move waits for its end.
      const wait=SAVER_MOVE_MS-(Date.now()-saverMovedAt);
      if(wait>0) {setTimeout(put,wait);return;}
      const back=layers[1-backdropFront];
      back.style.backgroundImage=`url("${src.replace(/["\\]/g,'\\$&')}")`;
      back.classList.add('on');layers[backdropFront].classList.remove('on');backdropFront=1-backdropFront;
    };
    img.onload=put;
    img.src=src;
  }
  // The phone's screensaver pick (web/remote.html, Settings): Smiski, a
  // scene, one of the fifty themes, or a picture held up in the photo scene
  // (or its collection taking turns). Smiski until the phone picks (Chris,
  // 2026-10-02). It is applied again only when it changes (or, for the
  // photo scene, when the photos do), so a scene chosen on the TV with left
  // or right is not undone every minute.
  let pickShown='';
  // The pick the phone made, kept on this TV too, so a page that has not
  // read it from the Mini yet (just started, or the read failed) shows his
  // pick, not Smiski (Chris, 2026-12-02).
  const lastPick=()=>{try {const p=JSON.parse(localStorage.getItem('jarvis-pick') || 'null');return p?.scene?p:null;} catch {return null;}};
  function showPick(always=false) {
    const pick=extras.pick?.scene?extras.pick:lastPick() || {scene:'smiski'};
    if(extras.pick?.scene) try {localStorage.setItem('jarvis-pick',JSON.stringify(extras.pick));} catch {}
    const key=JSON.stringify([pick,pick.scene==='photos'?(extras.photos || []).map(p=>p.src):0]);
    if(!always && key===pickShown) return;
    pickShown=key;
    // With the home screen up, a theme in the pick runs on under it.
    if(!standbyOn) {saver.rest?.(pick);wearSkin();return;}
    saver.show(pick);
    // The phone names what is up, so a pick that changed it is said at once.
    if(saver.where?.()?.scene!==saidView) sayStandby(true);
  }
  // The phone asked for the screensaver, often a moment after it saved a new
  // pick. The pick is read first and the screensaver starts on it, so the
  // old one never flashes up; a read that fails starts it all the same.
  function wantStandby() {
    lastActive=0;pickShown='';
    const read=loadExtras(true);
    if(!standbyOn) read.finally(()=>startStandby());
  }
  function feedSaver() {
    if(!saver) return;
    const w=weather && weather.ok!==false && weather.temp!=null?weather:null;
    // A story's picture comes through the room's own /photo route: hotlinked,
    // some news CDNs hand a TV a 1x1 pixel.
    const headlines=(extras.headlines || []).map(h=>h.image?{...h,photo:'/photo?src='+encodeURIComponent(h.image)+(TOKEN?'&token='+encodeURIComponent(TOKEN):'')}:h);
    saver.update({room:ROOM || 'Lights',weather:w,photos:extras.photos || [],music:extras.music || null,headlines,layouts:extras.layouts || {},themePrefs:extras.themePrefs || {},
      suggestions:extras.suggestions || [],
      lights:lights.filter(l=>l.reachable!==false).map(l=>({key:l.name,name:title(l),on:!!l.on,brightness:l.brightness,dimmable:!isPlug(l),
        color:/^[0-9a-f]{6}$/i.test(l.color || '')?'#'+l.color:'#ffa757'}))});
  }

  // ------------------------------------------------- the morning screen
  // The weekday wake (design/WAKE_AND_SLEEP.md, "How the pieces talk"). At
  // 8:35 the server shows stage kind `morning`, and this page lays it over
  // everything: the time, the date, last night's sleep, the weather, the
  // music, the day's meetings and, on a weekday, the money. Chris's rules
  // for a new TV screen (2026-10-27): the time is the biggest thing, every
  // word is in Geist, and no card, panel or blur sits behind a word. It
  // comes up slowly, like a sunrise, and goes in half a second. The server
  // sends it again every few minutes with fresh numbers, and then only the
  // words change. The page draws the clock; every other line is the
  // server's, already written, and a line that is null is gone.
  const MORNING_ROWS=7;
  let morningNode=null,morningParts={},morningMeetSig='',morningMoneySig='';
  const words=v=>v==null || typeof v==='object'?'':String(v).trim();
  // Set a line's words and hide it when it has none, so a missing line
  // never leaves a gap. The same words again touch nothing.
  const sayLine=(node,text,into=node)=>{if(into.textContent!==text) into.textContent=text;node.hidden=!text;};
  // "64° now, sunny, high 74°", from whichever parts came.
  function morningWeather(w) {
    if(!w || typeof w!=='object') return words(w);
    const deg=v=>v==null || v==='' || !Number.isFinite(Number(v))?'':Math.round(Number(v))+'°';
    return cap([deg(w.now) && deg(w.now)+' now',words(w.text).toLowerCase(),deg(w.high) && 'high '+deg(w.high)].filter(Boolean).join(', '));
  }
  // A small eighth note at the music line. It bobs a while when the alarm
  // rings (os.css, .ringing), then holds still.
  function morningNote() {
    const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path');
    svg.setAttribute('class','mo-note');svg.setAttribute('viewBox','0 0 24 30');svg.setAttribute('aria-hidden','true');
    path.setAttribute('d','M10 2h3c.4 3 2.6 4.6 5 6.2 2.2 1.5 3.6 3.8 2.6 7-.8-2.6-2.7-4.6-7.6-5.4V23.5c0 3.2-2.9 5.5-6.4 5.5-2.7 0-4.6-1.5-4.6-3.6 0-2.8 3-5 6.3-5 .6 0 1.2.1 1.7.2Z');
    svg.append(path);return svg;
  }
  function morningBuild() {
    const p=cls=>el('p',{class:cls});
    const m=morningParts={greet:p('mo-greet'),time:p('mo-time js-time'),date:p('mo-date'),sleep:p('mo-line'),wx:p('mo-line'),
      music:el('p',{class:'mo-line mo-music'},morningNote()),song:el('span'),head:p('mo-head'),meets:el('ol',{class:'mo-meets'}),
      money:el('div',{class:'mo-money'}),accounts:el('ul',{class:'mo-accounts'}),total:p('mo-total'),sun:el('div',{class:'mo-sun'})};
    m.music.append(m.song);m.money.append(m.accounts,m.total);
    const node=el('div',{id:'morning',class:'morning',hidden:true},m.sun,
      el('div',{class:'mo-body'},
        el('div',{class:'mo-left'},m.greet,m.time,m.date,el('div',{class:'mo-lines'},m.sleep,m.wx,m.music)),
        el('div',{class:'mo-right'},m.head,m.meets,m.money)));
    // Below the remote's pointer, above everything else on the page.
    stage.insertBefore(node,$('#tv-pointer'));
    return node;
  }
  // The meetings: a time, then the title. Past ones are dimmer. With more
  // than fit, the ones already over leave first, then the rest are counted.
  function morningMeetings(m) {
    const {head,meets}=morningParts;
    const rows=(Array.isArray(m?.rows)?m.rows:[]).filter(r=>r && words(r.title));
    const n=rows.length;
    const named=words(m?.label);
    sayLine(head,cap(!m?'':n?(named?named+', ':'')+n+(n===1?' meeting':' meetings'):words(m.empty)));
    let list=rows.slice();
    while(list.length>MORNING_ROWS && list[0].past) list.shift();
    const more=list.length>MORNING_ROWS?list.length-(MORNING_ROWS-1):0;
    if(more) list=list.slice(0,MORNING_ROWS-1);
    const sig=JSON.stringify([list.map(r=>[r.all_day?'All day':words(r.time),words(r.title),!!r.past]),more]);
    meets.hidden=!list.length;
    if(sig===morningMeetSig) return;
    morningMeetSig=sig;
    meets.replaceChildren(...list.map(r=>el('li',{class:r.past?'past':''},
      el('span',{class:'at'},r.all_day?'All day':words(r.time)),el('span',{class:'what'},words(r.title)))),
      ...(more?[el('li',{class:'more'},el('span',{class:'at'}),el('span',{class:'what'},`and ${more} more`))]:[]));
  }
  // The money: each account and its balance, then the total and how far it
  // moved since the last close ("Total $76,712, +$412 (+0.5%)"). Null on a
  // weekend, and then the block is gone.
  function morningMoney(money) {
    const {money:box,accounts,total}=morningParts;
    const rows=(Array.isArray(money?.rows)?money.rows:[]).filter(r=>r && words(r.name) && words(r.amount));
    const sum=words(money?.total);
    const moved=[words(money?.change),words(money?.pct) && `(${words(money.pct)})`].filter(Boolean).join(' ');
    const sig=JSON.stringify([rows.map(r=>[words(r.name),words(r.amount)]),sum,moved,money?.up]);
    box.hidden=!money || (!rows.length && !sum && !moved);
    if(sig===morningMoneySig) return;
    morningMoneySig=sig;
    accounts.replaceChildren(...rows.map(r=>el('li',{},el('span',{},words(r.name)),el('span',{class:'amount'},words(r.amount)))));
    accounts.hidden=!rows.length;
    const way=money?.up===true?'up':money?.up===false?'down':'';
    total.replaceChildren(...[sum && 'Total '+sum,sum && moved && ', ',moved && el('span',{class:way},moved)].filter(Boolean));
    total.hidden=!sum && !moved;
  }
  function morningFill(s) {
    const m=morningParts;
    morningNode.classList.toggle('ringing',s.ringing===true);
    sayLine(m.greet,words(s.greeting));
    sayLine(m.date,words(s.date));
    sayLine(m.sleep,words(s.sleep));
    sayLine(m.wx,morningWeather(s.weather));
    sayLine(m.music,words(s.music),m.song);
    morningMeetings(s.meetings && typeof s.meetings==='object'?s.meetings:null);
    morningMoney(s.money && typeof s.money==='object'?s.money:null);
  }
  // Up, down, or new words on the screen already up. Null takes it down.
  function morning(payload) {
    const want=payload!=null;
    if(want) {
      if(!morningNode) morningNode=morningBuild();
      morningFill(typeof payload==='object'?payload:{});
    }
    if(want===morningUp) return;
    morningUp=want;
    // Coming or going, the screen changed under a person, so the idle
    // clock starts again: Home is not covered by the screensaver the
    // moment the morning lifts.
    lastActive=Date.now();underRun();
    if(!want) return fade(morningNode,false,0,500,0);
    // A sunrise: the colour comes up over two seconds, gently at both
    // ends, and the glow at the foot climbs into place a little slower.
    const node=morningNode,leaving=node.classList.contains('is-leaving');
    const from=leaving?Number(getComputedStyle(node).opacity) || 0:0;
    node.classList.remove('is-leaving');node.hidden=false;clock();
    play(node,'fade',[{opacity:from},{opacity:1}],{duration:calm()?400:2000,easing:'cubic-bezier(.45,0,.3,1)'});
    if(!calm()) play(morningParts.sun,'rise',[{transform:'translateY(14%)',opacity:.3},{transform:'none',opacity:1}],{duration:2800,easing:'cubic-bezier(.3,.4,.25,1)'});
  }

  async function display() {
    try {
      const result=await api('/display');
      $('#pair-card').hidden=false;$('#tv-code').textContent=result.pin;
      const url=result.urls.find(url=>/192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\./.test(url)) || result.urls[0];
      $('#remote-url').textContent=url.replace(/^https?:\/\//,'');$('#remote-url').href=url;
    } catch(error) {feedback(error.message,true);}
    await status();
  }

  if(tv) {
    // For the QA harness and for a remote that wants the screensaver now.
    window.tvosStandby=wantStandby;
    // The bedroom's stage link (bridge.js) calls these for the remote's
    // presses while no app is open: the launcher is the page itself then.
    const pointer=$('#tv-pointer');let pointerTimer=0;
    const at=(fx,fy)=>{const r=stage.getBoundingClientRect();return {x:r.left+fx*r.width,y:r.top+fy*r.height,px:fx*1920,py:fy*1080};};
    window.tvos={
      key(name) {
        // The press that wakes the TV only wakes it. Before 2026-10-01 it
        // also pressed the highlighted tile, so waking opened an app.
        if(standbyOn) {if(!saver?.key(name)) activity();return;}
        activity();
        if(homeKey(name)) return;
        const dir={up:'up',down:'down',left:'left',right:'right'}[name];
        if(dir) return moveFocus(dir);
        if(name==='enter' || name==='space') return $('.focusable.is-focus')?.click();
        if((name==='back' || name==='escape' || name==='backspace') && location.hash && location.hash!=='#home') history.back();
      },
      // The dot is drawn here only outside the Jarvis app (a laptop browser,
      // the scratch server). Inside it the app draws a native one over the
      // page, and this page only moves the highlight under it.
      point(fx,fy,opts={}) {
        activity();
        const p=at(fx,fy);
        if(opts.draw!==false) {
          pointer.style.left=p.px+'px';pointer.style.top=p.py+'px';pointer.hidden=false;
          clearTimeout(pointerTimer);pointerTimer=setTimeout(()=>{pointer.hidden=true;},2500);
        }
        const hit=document.elementFromPoint(p.x,p.y)?.closest('.focusable');if(hit) focusOn(hit,true);
      },
      click(fx,fy) {
        if(standbyOn) {activity();return '';}
        activity();
        const p=at(fx,fy);const hit=document.elementFromPoint(p.x,p.y)?.closest('button,a');
        if(!hit) return '';hit.click();return hit.getAttribute('aria-label') || hit.textContent.trim().slice(0,40);
      },
      // The phone asked: start the screensaver, or refresh it, with what
      // the phone just picked.
      standby() {wantStandby();},
      // The phone's Previous and Next theme: the first press starts the
      // screensaver, each one after takes a step. Null off the home screen.
      theme(dir) {
        if(!standbyOn) {lastActive=0;startStandby(true);return standbyOn?saver?.where?.()||null:null;}
        const t=saver?.step?.(dir)||null;sayStandby(true);return t;
      },
      // Night mode asks for a dark screen; anything else is the launcher.
      // ('idle' is also how the server starts, so only 'black' means dark.)
      // The app's panel opening or closing is the launcher's cue to rest or
      // come back. The dark screen fades in slowly and lifts quickly.
      // The weekday wake asks for the morning screen, which lies over
      // everything the same way and closes the screensaver too.
      stage(s) {
        dark=s.kind==='black';
        morning(s.kind==='morning'?s.payload || {}:null);
        if((dark || morningUp) && standbyOn) {standbyOn=false;saverMovedAt=Date.now();saver?.hide();sayStandby(true);}
        fade($('#blackout'),dark,600,260,0);
        // An app that opens or closes is a person at the remote, so the idle
        // clock starts again. Presses inside an app never reach this page:
        // 121 times the screensaver covered Home a median 56 s after an app
        // closed (audit 2026-10-25).
        if(panelUp!==(s.kind==='panel')) {
          panelUp=s.kind==='panel';lastActive=Date.now();
          // Before rest(), so the tile is read where it stands now.
          if(panelUp) growApp(s.payload?.src || ''); else dropGrown();
          rest();
        }
        // An app opened over the screensaver ends it, so closing the app
        // lands on the apps, not on a screensaver nobody asked for.
        if(panelUp && standbyOn) activity();
      },
    };
    fit();addEventListener('resize',fit);
    addEventListener('hashchange',showScreen);
    document.addEventListener('keydown',event=> {
      const dir={ArrowUp:'up',ArrowDown:'down',ArrowLeft:'left',ArrowRight:'right'}[event.key];
      // OK and Back go to the screensaver too: a theme that took the remote
      // uses them (tvos/standby.js, themeKey). Unused, they wake the TV.
      const asleep=dir || {Enter:'enter',' ':'enter',Escape:'escape',Backspace:'back'}[event.key];
      if(standbyOn) {event.preventDefault();if(!(asleep && saver?.key(asleep))) activity();return;}
      activity();
      const cur=$('.focusable.is-focus') || document.activeElement;
      // Select presses the highlighted thing ourselves, so it works whether
      // or not the browser thinks this window has the keyboard.
      if((event.key==='Enter' || event.key===' ') && cur?.classList?.contains('focusable')) {event.preventDefault();cur.click();return;}
      if(dir && cur?.dataset?.bar && (dir==='left' || dir==='right')) {
        // A focused brightness bar takes left and right as dimmer and brighter.
        event.preventDefault();
        const l=lights.find(x=>x.name===cur.dataset.bar);
        if(l) setLight({name:l.name,on:true,brightness:Math.max(1,Math.min(100,(l.on?l.brightness || 0:0)+(dir==='right'?10:-10)))});
        return;
      }
      const named=dir || {Escape:'escape',Backspace:'backspace'}[event.key];
      if(named && homeKey(named)) {event.preventDefault();return;}
      if(dir) {event.preventDefault();moveFocus(dir);return;}
      if((event.key==='Escape' || event.key==='Backspace') && location.hash && location.hash!=='#home') {event.preventDefault();history.back();}
    });
    // A mouse wheel or trackpad over the row walks it, one app a step.
    let wheelAt=0;
    $('#mn-row')?.addEventListener('wheel',event=> {
      event.preventDefault();
      const now=Date.now(),d=Math.abs(event.deltaX)>Math.abs(event.deltaY)?event.deltaX:event.deltaY;
      if(!d || now-wheelAt<160) return;
      wheelAt=now;focusRow(rowAt+(d>0?1:-1));
    },{passive:false});
    for(const kind of ['mousemove','mousedown','wheel','touchstart']) document.addEventListener(kind,activity,{passive:true});
    document.addEventListener('click',event=> {
      press(event.target.closest?.('.focusable'));
      const go=event.target.closest('[data-go]');
      if(go) location.hash=go.dataset.go==='home'?'':go.dataset.go;
      const all=event.target.closest('[data-light-all]');if(all) setLight({name:'all',on:all.dataset.lightAll==='on'});
    });
    // The home clock turns over on the minute itself. It used to look every
    // 15 seconds, so it could be late, and a late clock changed its digits
    // at the press that started the screensaver.
    const everyMinute=()=>{clock();setTimeout(everyMinute,60000-Date.now()%60000+30);};
    everyMinute();
    drawSky();renderHint();
    renderWeather();loadWeather();setInterval(loadWeather,15*60*1000);
    // What the screensaver touches on the home screen as it comes and
    // goes: the clock its big clock grows out of, and the parts beside
    // that clock, which fade out of the big clock's way. The lights and
    // the wallpaper hold still under the picture. `rise` is the row of
    // apps, which rises into place on a wake and holds still coming up.
    // `whole` is the home screen as one thing, for a picture that is
    // see-through.
    const homeParts=()=>screenNow()?.dataset.screen==='home'?{clock:$('#tv-time'),
      parts:$$('#tv-ampm,.mn-top .date,#tv-now'),rise:rowTiles(),whole:$('#screen-home')}:{};
    // Theme 78 draws the saved island; the screensaver reads it only while
    // that theme is on (tvos/standby.js islandFeed).
    saver=window.JarvisStandby?.mount({onWake:activity,home:homeParts,islandRead:()=>api('/island/tv'),onEdge:stripFrame,onToggleLight(name) {
      const l=lights.find(x=>x.name===name);if(l) setLight({name,on:!l.on});
    },onUnder(id) {
      // A theme under the page: the page goes see-through where the
      // wallpaper was, so the theme shows through it.
      document.body.classList.toggle('under',Boolean(id));underRun();wearSkin();
      // The phone wears what rests under the home screen, so it is told.
      if(!standbyOn) sayStandby(true);
    },onThemeFault(info) {
      // The flow may stand in for the theme now, so the Mini hears the new
      // view with the fault.
      sayStandby(true,info);
    }}) || null;
    wearSkin();
    setInterval(()=>{
      if(document.hidden) return;
      if(!standbyOn && Date.now()-lastActive>IDLE_MS) startStandby();
      else if(features.has('standby')) loadExtras();
      showBackdrop();sayStandby();wearSkin();
    },10000);
    setInterval(()=>{if(!document.hidden && features.has('lights')) loadLights();},30000);
  }

  // ===================================================== the phone remote
  let typeTo='tv';
  function setMode(next) {
    const typing=next==='keyboard';
    for(const item of $$('#tabs [data-mode]')) item.setAttribute('aria-pressed',String(item.dataset.mode===next));
    for(const panel of $$('[data-panel]')) panel.hidden=panel.dataset.panel!==next;
    $('#tabs').hidden=typing;$('#device').hidden=typing;$('#typing-done').hidden=!typing;
    if(typing) setTimeout(()=>$('#keyboard-text').focus(),30);
    if(next==='room') {loadLights();if(!looks.length) loadLooks();}
  }
  function setTypeTo(next) {
    typeTo=next;
    for(const b of $$('[data-type]')) b.setAttribute('aria-pressed',String(b.dataset.type===next));
    const jarvis=next==='jarvis';
    $('#typing-hint').textContent=jarvis?'Ask for an app, a search inside one, or the lights. “Open Hulu”, “find Severance on Netflix”, “lights off”.':'Click a field on the TV first. Your text goes there when you send it.';
    $('#keyboard-text').placeholder=jarvis?'Ask Jarvis…':'Search…';
    $('#enter-row').hidden=jarvis;$('#typing-keys').hidden=jarvis;
  }
  function renderApps() {
    const key=app=>el('button',{type:'button',class:'app-key',data:{service:app.id},'aria-label':'Open '+app.name,
      onclick:()=>{feedback('Opening '+app.name+' on the TV');send({type:'launch',service:app.id});}},app.name);
    const main=catalog.filter(a=>a.group==='main');
    $('#rc-main').replaceChildren(...main.slice(0,9).map(key));
    const box=$('#rc-groups');box.replaceChildren();
    const sets=[...(main.length>9?[{name:'More apps',apps:main.slice(9)}]:[]),
      ...groups.filter(g=>g.id!=='main').map(g=>({name:g.name,apps:catalog.filter(a=>a.group===g.id)}))];
    for(const g of sets) {
      if(!g.apps.length) continue;
      const list=el('div',{class:'app-keys group-apps',hidden:true},...g.apps.map(key));
      const row=el('button',{type:'button',class:'group-row plain','aria-expanded':'false',onclick:()=>{list.hidden=!list.hidden;row.setAttribute('aria-expanded',String(!list.hidden));}},
        el('span',{},g.name),el('span',{class:'count'},String(g.apps.length)));
      box.append(row,list);
    }
    for(const k of $$('.app-key')) k.classList.toggle('live',k.dataset.service===currentApp);
    ready();
  }
  function renderPhoneLights() {
    $('#light-list').replaceChildren(...lights.map(l=> {
      const plug=isPlug(l),b=l.brightness || 60;
      const card=el('div',{class:'light-card',data:{light:l.name}},
        el('div',{class:'lc-row'},el('strong',{},title(l)),el('small',{},lightLabel(l)),
          el('button',{type:'button',class:'switch-sm','aria-pressed':String(Boolean(l.on)),'aria-label':(l.on?'Turn off ':'Turn on ')+l.name,onclick:()=>setLight({name:l.name,on:!l.on})})));
      if(plug) card.append(el('span',{class:'note'},'Smart plug: on and off only.'));
      else {
        const slider=el('input',{type:'range',class:'slider',min:1,max:100,step:1,'aria-label':'Brightness for '+l.name,style:{'--pct':b+'%'}});
        slider.value=b;
        slider.addEventListener('input',()=>slider.style.setProperty('--pct',slider.value+'%'));
        slider.addEventListener('change',()=>{slider.blur();setLight({name:l.name,on:true,brightness:Number(slider.value)});});
        card.append(slider);
        if(canColour(l)) card.append(el('div',{class:'swatches'},...SWATCHES.map(hex=>el('button',{type:'button',class:'swatch'+((l.color || '').toLowerCase()===hex?' picked':''),
          style:{'--sw':'#'+hex},'aria-label':'Colour '+hex,onclick:()=>setLight({name:l.name,on:true,color:hex})}))));
      }
      return card;
    }));
  }

  if(!tv) {
    $('#rc-room').textContent=ROOM;$('#pair-eyebrow').textContent=ROOM;$('#sheet-title').textContent=ROOM;
    for(const button of $$('[data-key]')) button.addEventListener('click',()=>send({type:'key',key:button.dataset.key}));
    for(const button of $$('[data-action]')) button.addEventListener('click',()=> {
      const kind=button.dataset.action;
      send(kind==='home'?{type:'home'}:kind==='ambient'?{type:features.has('ambient')?'ambient':'standby'}:kind==='lightsync'?{type:'lightsync'}:{type:'click',button:kind==='right-click'?'right':'left'});
    });
    for(const button of $$('[data-tv]')) button.addEventListener('click',()=>send({type:'tv',what:button.dataset.tv}));
    for(const button of $$('[data-input]')) button.addEventListener('click',()=>send({type:'tv',what:'input',input:button.dataset.input}));
    for(const button of $$('[data-sleep]')) button.addEventListener('click',()=>{send({type:'sleep',minutes:Number(button.dataset.sleep)});setTimeout(status,400);});
    for(const button of $$('[data-mode]')) button.addEventListener('click',()=>setMode(button.dataset.mode));
    for(const button of $$('[data-type]')) button.addEventListener('click',()=>setTypeTo(button.dataset.type));
    $('#typing-done').addEventListener('click',()=>{$('#keyboard-text').blur();setMode('remote');});
    for(const button of $$('[data-light-all]')) button.addEventListener('click',()=>setLight({name:'all',on:button.dataset.lightAll==='on'}));
    setInterval(()=>{if(!document.hidden) loadLights();},30000);
    const sheet=$('#sheet');
    $('#device').addEventListener('click',()=>{sheet.hidden=false;});
    $('#sheet-close').addEventListener('click',()=>{sheet.hidden=true;});
    sheet.addEventListener('click',event=>{if(event.target===sheet) sheet.hidden=true;});
    for(const b of $$('#sheet [data-key],#sheet [data-action],#sheet [data-tv]')) b.addEventListener('click',()=>{sheet.hidden=true;});
    if(PAIRING) {
      const input=$('#pair-code'),boxes=$$('#code-boxes span');
      const drawCode=()=>{const v=input.value.replace(/\D/g,'').slice(0,6);if(v!==input.value) input.value=v;boxes.forEach((b,i)=>{b.textContent=v[i] || '';b.classList.toggle('at',document.activeElement===input && i===Math.min(v.length,5));});};
      for(const kind of ['input','focus','blur']) input.addEventListener(kind,drawCode);
      $('#pair-form').addEventListener('submit',async event=> {
        event.preventDefault();$('#pair-error').textContent='';
        try {await api('/pair',{pin:input.value});input.value='';drawCode();await status();}
        catch(error) {$('#pair-error').textContent=error.message;}
      });
    }
    $('#reconnect').addEventListener('click',()=>{sheet.hidden=true;status();});
    $('#unpair').addEventListener('click',async()=> {sheet.hidden=true;try {await api('/unpair',{});pairingNeeded();} catch(error) {feedback(error.message,true);}});
    $('#keyboard-form').addEventListener('submit',async event=> {
      event.preventDefault();const input=$('#keyboard-text'),text=input.value;if(!text.trim()) return;
      const button=event.submitter || $('#keyboard-form button');button.disabled=true;
      try {
        let result;
        if(typeTo==='jarvis') result=await ordered('/command',{text});
        else {const actions=[{type:'text',text}];if($('#keyboard-enter').checked) actions.push({type:'key',key:'enter'});result=await ordered('/actions',{actions});}
        if(input.value===text) input.value='';
        feedback(result.message || result.say || 'Sent to the TV.');
        if(typeTo==='jarvis') {await status();loadLights();}
      } catch(error) {feedback(error.message,true);} finally {button.disabled=false;}
    });

    // The pad: Pointer (slide, tap, two fingers, hold) or Arrows (swipe, tap).
    const pad=$('#touchpad'),mark=$('#touch-mark'),word=$('#pad-word'),pointers=new Map();
    let padMode='pointer',start=null,last=null,anchor=null,multiple=false,distance=0,holdTimer=null,held=false,lastMoveAt=0;
    const WORDS={up:'Up',down:'Down',left:'Left',right:'Right',enter:'Select'};
    function setPad(next) {
      padMode=next;pad.classList.toggle('arrows',next==='arrows');
      for(const b of $$('[data-pad]')) b.setAttribute('aria-pressed',String(b.dataset.pad===next));
      $('#pad-hint1').textContent=next==='arrows'?'Swipe to move · tap to select':'Slide to move · tap to click';
      $('#pad-hint2').textContent=next==='arrows'?'Hold and keep swiping to repeat':features.has('right_click')?'Two fingers to scroll · hold for right click':'Two fingers to scroll';
      word.hidden=true;
    }
    for(const b of $$('[data-pad]')) {b.addEventListener('click',event=>{event.stopPropagation();setPad(b.dataset.pad);});b.addEventListener('pointerdown',event=>event.stopPropagation());}
    const center=()=> {const points=[...pointers.values()];return points.length?{x:points.reduce((n,p)=>n+p.x,0)/points.length,y:points.reduce((n,p)=>n+p.y,0)/points.length}:null;};
    const showMark=(x,y)=>{const r=pad.getBoundingClientRect();mark.style.left=(x-r.left)+'px';mark.style.top=(y-r.top)+'px';mark.hidden=false;};
    const say=key=>{word.textContent=WORDS[key];word.hidden=false;};
    pad.addEventListener('pointerdown',event=> {
      if(!connected) return;event.preventDefault();pad.setPointerCapture?.(event.pointerId);
      pointers.set(event.pointerId,{x:event.clientX,y:event.clientY});
      if(pointers.size===1) {
        start=Date.now();distance=0;multiple=false;held=false;anchor={x:event.clientX,y:event.clientY};lastMoveAt=0;
        clearTimeout(holdTimer);
        if(padMode==='pointer' && features.has('right_click')) holdTimer=setTimeout(()=>{if(distance<8 && pointers.size===1) {held=true;send({type:'click',button:'right'});feedback('Right click');}},550);
      }
      if(pointers.size>1) {multiple=true;clearTimeout(holdTimer);}
      last=center();showMark(last.x,last.y);
    });
    pad.addEventListener('pointermove',event=> {
      if(!connected || !pointers.has(event.pointerId)) return;event.preventDefault();
      pointers.set(event.pointerId,{x:event.clientX,y:event.clientY});const next=center();
      const dx=next.x-last.x,dy=next.y-last.y;distance+=Math.hypot(dx,dy);
      showMark(next.x,next.y);
      if(padMode==='arrows') {
        const ax=next.x-anchor.x,ay=next.y-anchor.y;
        if(Math.max(Math.abs(ax),Math.abs(ay))>=40) {
          const key=Math.abs(ax)>Math.abs(ay)?(ax>0?'right':'left'):(ay>0?'down':'up');
          send({type:'key',key});say(key);anchor={x:next.x,y:next.y};
        }
      } else if(pointers.size>1) send({type:'scroll',dx:-dx*2,dy:-dy*2});
      else {
        // A trackpad's gain: slow for precision, more when the finger moves
        // fast. 0.7x under a creep, 2.2x at a flick, on top of the speed slider.
        const now=performance.now(),dt=Math.max(4,now-(lastMoveAt || now-16));lastMoveAt=now;
        const v=Math.hypot(dx,dy)/dt,gain=Math.min(2.2,Math.max(0.7,0.7+v*0.9));
        const speed=Number($('#sensitivity').value)*gain;send({type:'move',dx:dx*speed,dy:dy*speed});
      }
      last=next;
    });
    const release=(event,cancel=false)=> {
      if(!pointers.has(event.pointerId)) return;pointers.delete(event.pointerId);
      if(!pointers.size) {
        clearTimeout(holdTimer);
        const tap=!cancel && !multiple && !held && distance<10 && Date.now()-start<500;
        if(tap) {if(padMode==='arrows') {send({type:'key',key:'enter'});say('enter');} else send({type:'click',button:'left'});}
        mark.hidden=true;start=null;last=null;
      } else last=center();
    };
    pad.addEventListener('pointerup',event=>release(event));pad.addEventListener('pointercancel',event=>release(event,true));pad.addEventListener('lostpointercapture',event=>release(event,true));
    pad.addEventListener('contextmenu',event=>event.preventDefault());
    document.addEventListener('visibilitychange',()=> {pointers.clear();start=null;last=null;mark.hidden=true;queue=[];if(!document.hidden) status();});
    setPad('pointer');setTypeTo('tv');
  }

  loadCatalog().then(()=>{if(tv) showScreen();}).catch(error=>feedback(error.message,true));
  if(tv && PAIRING) {display();setInterval(display,60000);}
  else status().then(()=>{if(tv) showScreen();});
  if(tv && !PAIRING) $('#tv-hint-remote').hidden=false;
  setInterval(()=>{if(!document.hidden) status();},tv?5000:3000);
})();
