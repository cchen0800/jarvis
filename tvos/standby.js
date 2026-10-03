// The screensaver both TVs share. Chris, 2026-10-01: "mainly a beautiful
// screensaver", with small cards on top, each about a twenty-fifth of the
// screen (one 384x216 tile of a five-by-five grid).
//
// The picture is one of five scenes, and they take turns every 3 minutes:
//   smiski  Smiski figurines by a stream, a video: by day in the sun, after
//           dark glowing green (Chris, 2026-10-02; both TVs start on it)
//   flow    particles of light circling a slow ring
//   aurora  ribbons of green and blue over a starry sky
//   sky     the night sky, a big moon and shooting stars
//   photos  a Bing or Wallhaven picture, drifting slowly
// Over it: the clock, and up to four cards in one line along the bottom
// (weather, what Spotify is playing, the lights, one headline at a time
// with its picture).
//
// The page that loads this owns when it starts and stops; this file only
// draws, and reads nothing from the network itself:
//
//   const saver = JarvisStandby.mount({onWake, onToggleLight});
//   saver.update({room, weather, music, photos, lights, headlines});
//   saver.show({scene, photo}); saver.hide(); saver.key('left') -> true if used
//   saver.configure({font, night})
//
// Left and right change the scene, and it then stays. Up and down hide and
// show the cards. Any other key is the page's to treat as "wake up".
//
// After the five scenes, left and right walk on through the fifty designed
// themes (design/screensavers, served beside this file at themes/). A theme
// is a whole page with its own clock and cards, so it runs in a frame over
// the backdrop and this file's clock and cards step aside. The frame is made
// when its theme comes up and thrown away when it goes, so only one theme
// ever draws. The automatic turn stays on the five scenes.
(function() {
  'use strict';
  // name -> [family, weight, style]. Cell widths are measured from the
  // font itself once it loads, so no font clips or gapes.
  const FONTS={
    'Condensed bold':['"JSB Anton",sans-serif',400,'normal'],
    'Rounded bold':['"JSB Nunito",ui-rounded,sans-serif',900,'normal'],
    'Instrument Serif':['"JSB Instrument Serif",serif',400,'italic'],
    'Bricolage Grotesque':['"JSB Bricolage",sans-serif',700,'normal'],
    'Unbounded':['"JSB Unbounded",sans-serif',600,'normal'],
    'Big Shoulders':['"JSB Big Shoulders",sans-serif',800,'normal'],
    'Geist':['"JSB Geist",sans-serif',400,'normal'],
  };
  const SCENES=['smiski','flow','aurora','sky','photos'];
  const SCENE_MS=3*60000,PHOTO_MS=3*60000,STORY_MS=20000,DRIFT_MS=60000;
  const KEY='jarvis-standby';
  // Where the themes are: beside this file, so /tvos/standby.js finds
  // /tvos/themes/ in the bedroom and /standby.js finds /themes/ in the
  // living room.
  const BASE=(document.currentScript?.src||'').replace(/standby\.js(\?.*)?$/,'themes/');
  const THEME_ID=/^\d\d-[a-z0-9-]+$/;
  // The Smiski clips, in tvos/video/: /tvos/video/ in the bedroom, /video/
  // in the living room. From 6 AM to 6 PM the day clip, otherwise the night
  // clip and the plain dark one in turn, the same hours as the weather card.
  const VIDEO=(document.currentScript?.src||'').replace(/standby\.js(\?.*)?$/,'video/');
  const CLIPS={day:['day'],night:['night','dark']};
  // One clip held up whatever the hour, as the phone's Settings page asks.
  const HELD={'smiski-day':'day','smiski-night':'night','smiski-dark':'dark'};
  const CLIP_FADE=1.2;  // seconds the next clip takes to fade in over the last

  const el=(tag,cls,...kids)=>{const n=document.createElement(tag);if(cls) n.className=cls;for(const k of kids) n.append(k);return n;};
  const css=(n,props)=>{for(const [k,v] of Object.entries(props)) n.style.setProperty(k,v);return n;};
  const rng=seed=>{let s=seed;return()=>(s=(s*16807)%2147483647)/2147483647;};
  const cap=s=>s?s.charAt(0).toUpperCase()+s.slice(1):'';
  const url=src=>`url("${String(src).replace(/["\\\n]/g,'')}")`;

  // Motion: every animation here runs once and ends, so the screensaver
  // never adds a loop of its own under the glass cards. Only transform and
  // opacity move, and a reduced-motion screen gets the plain fade alone.
  const EASE='cubic-bezier(.2,.8,.2,1)';
  const calm=()=>matchMedia('(prefers-reduced-motion: reduce)').matches;
  const moves=n=>Boolean(n && n.animate && !document.hidden && !calm());

  const ago=at=>{if(!at) return '';const m=Math.max(1,Math.round((Date.now()/1000-at)/60));return m<60?`${m} min ago`:m<1440?`${Math.round(m/60)} hr ago`:`${Math.round(m/1440)} d ago`;};
  const lightValue=l=>!l.on?'Off':l.dimmable===false||l.brightness==null?'On':Math.round(l.brightness)+'%';
  // The list of themes is a script beside them (themes.js sets
  // window.THEMES), loaded once, the first time a screensaver is made.
  function loadThemes(done) {
    const ready=()=>done((window.THEMES||[]).filter(t=>t&&THEME_ID.test(t.id)&&t.id!=='00-example')
      .map(t=>({id:t.id,name:String(t.name||t.id)})).sort((a,b)=>a.id.localeCompare(b.id)));
    if(window.THEMES) return ready();
    if(!BASE.includes('themes/')) return;
    const s=document.createElement('script');s.src=BASE+'themes.js';s.onload=ready;document.head.append(s);
  }

  function load() {try {return JSON.parse(localStorage.getItem(KEY)||'{}')||{};} catch {return {};}}
  function save(v) {try {localStorage.setItem(KEY,JSON.stringify(v));} catch {}}

  // ------------------------------------------------------------ the clock
  // Each digit is a one-em window over a column of 0 to 9. The column slides
  // to the digit with a slight overshoot, each one a little later than the
  // one before it.
  function Clock() {
    const root=el('span','jsb-clock'),digits=el('span','jsb-digits'),ampm=el('span','jsb-ampm');
    root.append(digits,ampm);
    let shape='',cols=[];
    return {
      root,
      set(text,period,roll) {
        ampm.textContent=period;
        const nextShape=text.replace(/\d/g,'0');
        if(nextShape!==shape) {
          shape=nextShape;cols=[];digits.replaceChildren();
          [...text].forEach(ch=>{
            if(ch===':') return digits.append(el('span','jsb-colon',':'));
            const col=el('span','jsb-col');for(let d=0;d<10;d++) col.append(el('span','',String(d)));
            cols.push(col);digits.append(el('span','jsb-cell',col));
          });
          roll=true;
        }
        const nums=[...text].filter(ch=>ch!==':').map(Number);
        const place=()=>cols.forEach((col,i)=>{col.style.transitionDuration=(0.9+i*0.12)+'s';col.style.transform=`translateY(-${nums[i]}em)`;});
        if(roll) {
          // From zero, after a beat, the way the design opens.
          cols.forEach(col=>{col.style.transitionDuration='0s';col.style.transform='translateY(0)';});
          void digits.offsetWidth;setTimeout(place,350);
        } else place();
      },
    };
  }

  // ------------------------------------------------------------ the scenes
  function stars(box,n,seed,maxY) {
    const r=rng(seed);
    for(let i=0;i<n;i++) {
      const s=r()<.15?3:r()<.5?2:1.4;
      box.append(css(el('i','jsb-star'),{left:r()*100+'%',top:r()*maxY+'%',width:s+'px',height:s+'px',
        'animation-duration':(2.2+r()*4)+'s','animation-delay':(-r()*6)+'s'}));
    }
  }
  function moon(d,right,top) {
    const m=css(el('div','jsb-moon'),{right:right+'px',top:top+'px',width:d+'px',height:d+'px'});
    m.append(css(el('i','halo'),{inset:(-d*.8)+'px'}),css(el('i','disc'),{'box-shadow':`0 0 ${d*.45}px rgb(255 236 200 / .45)`}),
      css(el('i','crater'),{left:'54%',top:'48%',width:d*.18+'px',height:d*.18+'px'}),
      css(el('i','crater'),{left:'26%',top:'60%',width:d*.11+'px',height:d*.11+'px'}));
    return m;
  }
  function auroraScene() {
    const box=el('div','jsb-scene jsb-aurora');stars(box,70,11,60);
    for(const [top,h,cols,dur,delay,op] of [
      ['8%',360,'rgb(156 232 180 / 0) 15%,rgb(156 232 180 / .65) 35%,rgb(26 142 210 / .5) 60%,rgb(96 32 255 / 0) 85%',22,0,.9],
      ['22%',300,'rgb(26 142 210 / 0) 20%,rgb(26 142 210 / .55) 45%,rgb(156 232 180 / .55) 65%,rgb(26 142 210 / 0) 85%',28,-7,.8],
      ['2%',260,'rgb(96 32 255 / 0) 20%,rgb(96 32 255 / .45) 50%,rgb(240 122 82 / .30) 70%,rgb(96 32 255 / 0) 90%',34,-14,.7],
      ['36%',220,'rgb(156 232 180 / 0) 25%,rgb(156 232 180 / .35) 50%,rgb(156 232 180 / 0) 80%',18,-4,.6]])
      box.append(css(el('i','jsb-ribbon'),{top,height:h+'px',background:`linear-gradient(90deg,transparent 5%,${cols},transparent 95%)`,
        opacity:op,'animation-duration':dur+'s','animation-delay':delay+'s'}));
    box.append(el('i','jsb-ground'));
    return box;
  }
  function skyScene() {
    const box=el('div','jsb-scene jsb-night');stars(box,110,3,78);
    box.append(css(el('i','jsb-shoot'),{right:'20%',top:'10%',width:'260px'}),
      css(el('i','jsb-shoot'),{right:'48%',top:'6%',width:'180px','animation-duration':'17s','animation-delay':'-6s'}),
      moon(200,260,150),el('i','jsb-horizon'));
    return box;
  }
  // Light: particles flowing round a breathing ring. It draws only while
  // its scene is up and the screensaver shows.
  // The Smiski scene. Each clip is ten seconds, so two videos take turns:
  // the next starts a little before the last one ends and fades in over it,
  // and the loop never jumps back to its first frame. Silent, and playing
  // only while its scene is up and the screensaver shows.
  function smiskiScene() {
    const box=el('div','jsb-scene jsb-smiski');
    const vids=[0,1].map(()=>{
      const v=el('video');v.muted=true;v.defaultMuted=true;v.playsInline=true;v.preload='auto';
      for(const a of ['muted','playsinline','aria-hidden']) v.setAttribute(a,a==='aria-hidden'?'true':'');
      box.append(v);return v;
    });
    let front=0,count=0,running=false,parked=0,held=null;
    const next=()=>{const h=new Date().getHours(),list=held?[held]:CLIPS[h<6||h>=18?'night':'day'];return VIDEO+'smiski-'+list[count++%list.length]+'.mp4';};
    function cue(v) {
      const src=next();
      if(v.getAttribute('src')===src) v.currentTime=0;else v.src=src;
      v.play()?.catch(()=>{});
    }
    function swap() {
      if(!running) return;
      const old=vids[front];front=1-front;const v=vids[front];
      cue(v);v.classList.add('on');old.classList.remove('on');
      clearTimeout(parked);parked=setTimeout(()=>{if(!old.classList.contains('on')) old.pause();},CLIP_FADE*1000+300);
    }
    for(const v of vids) {
      v.addEventListener('timeupdate',()=>{if(v===vids[front] && v.duration && v.duration-v.currentTime<CLIP_FADE) swap();});
      v.addEventListener('ended',()=>{if(v===vids[front]) swap();});
    }
    // A browser pauses a silent video on a page nobody can see; when the
    // page shows again, the clip carries on.
    document.addEventListener('visibilitychange',()=>{if(running && !document.hidden && vids[front].paused) vids[front].play()?.catch(()=>{});});
    return {box,
      // Keep one clip up (day, night or dark), or none: the hour picks.
      hold(clip=null) {
        if(clip===held) return;
        held=clip;
        if(running) swap();else vids[front].removeAttribute('src');
      },
      start() {if(running) return;running=true;const v=vids[front];if(!v.getAttribute('src') || v.ended) cue(v);else v.play()?.catch(()=>{});v.classList.add('on');},
      stop() {running=false;clearTimeout(parked);for(const v of vids) v.pause();}};
  }
  function flowScene(isOn) {
    const box=el('div','jsb-scene jsb-flow'),c=el('canvas');c.width=1920;c.height=1080;
    box.append(el('i','jsb-flow-halo'),c);
    const ctx=c.getContext('2d'),W=1920,H=1080;
    const colours=['rgba(26,142,210,.55)','rgba(255,252,225,.45)','rgba(240,122,82,.6)','rgba(157,178,217,.5)','rgba(246,185,166,.5)'];
    const r=rng(7);
    const spawn=p=>{const a=r()*Math.PI*2,rad=260+r()*260;p.x=W/2+Math.cos(a)*rad;p.y=H/2+Math.sin(a)*rad*.62;p.life=200+r()*500;p.c=colours[Math.floor(r()*colours.length)];return p;};
    const ps=Array.from({length:1700},()=>spawn({}));
    let frame=0,running=false;
    const step=t=>{
      ctx.globalCompositeOperation='source-over';ctx.fillStyle='rgba(8,8,12,.075)';ctx.fillRect(0,0,W,H);
      ctx.globalCompositeOperation='lighter';
      const R=330+Math.sin(t*.0004)*90,cx=W/2+Math.sin(t*.00013)*120,cy=H/2+Math.cos(t*.00017)*50;
      for(const p of ps) {
        const dx=p.x-cx,dy=(p.y-cy)/.62,d=Math.hypot(dx,dy)||1;
        const f=Math.sin(p.x*.003+t*.0003)*Math.cos(p.y*.0035-t*.0002)*4;
        p.x+=(-dy/d*1.1+Math.cos(f)*.9-(d-R)/d*dx*.006)*1.5;
        p.y+=(dx/d*1.1*.62+Math.sin(f)*.9-(d-R)/d*dy*.006*.62)*1.5;
        if(--p.life<0||p.x<0||p.x>W||p.y<0||p.y>H) spawn(p);
        ctx.fillStyle=p.c;ctx.fillRect(p.x,p.y,1.8,1.8);
      }
      if(running && isOn()) frame=requestAnimationFrame(step);else running=false;
    };
    ctx.fillStyle='#08080c';ctx.fillRect(0,0,W,H);
    // Start with a developed field of light instead of a nearly black frame.
    for(let i=0;i<65;i++) step(i*16);
    return {box,start() {if(running) return;running=true;frame=requestAnimationFrame(step);},stop() {running=false;cancelAnimationFrame(frame);}};
  }

  function mount(opts={}) {
    const settings={font:'Condensed bold',night:false,...load()};
    delete settings.layout;
    let data={room:'',weather:null,music:null,photos:[],lights:[],headlines:[]};
    const warm=new Map();
    let themes=[],frame=null,nameTimer=0;
    let shown=false,scene='flow',pinnedScene=null,sceneAt=0,timers=[],pinnedPhoto=null,photoAt=-1,story=0,lastText='';
    // A theme asked for before the list of themes has loaded comes up as
    // soon as the list is here.
    let wanted=null;
    loadThemes(list=>{
      themes=list;
      if(wanted && isTheme(wanted)) {pinnedScene=wanted;if(shown) setScene(wanted);}
      wanted=null;
    });
    // The arrive and leave animations now running; the next show or hide
    // cancels them, so a fast wake and sleep never leaves a card half faded.
    let flight=[];
    const land=()=>{for(const a of flight) a.cancel();flight=[];};
    const fly=(n,frames,opts)=>{if(!moves(n)) return null;const a=n.animate(frames,{easing:EASE,...opts});a.finished.catch(()=>{});flight.push(a);return a;};

    const root=el('div','jsb');root.hidden=true;root.setAttribute('aria-hidden','true');

    // the scenes fill the whole screen, whatever its shape
    const flow=flowScene(()=>shown && scene==='flow'),smiski=smiskiScene();
    const photoA=el('div','jsb-photo'),photoB=el('div','jsb-photo');let photoFront=photoA;
    const scenes={smiski:smiski.box,flow:flow.box,aurora:auroraScene(),sky:skyScene(),
      photos:el('div','jsb-scene jsb-photos',el('div','jsb-photo-none'),photoA,photoB)};
    const themeBox=el('div','jsb-scene jsb-theme');
    const backdrop=el('div','jsb-backdrop',...SCENES.map(s=>scenes[s]),themeBox,el('div','jsb-shade'));

    // the clock and the cards sit on a 1920x1080 stage, scaled to fit
    const stage=el('div','jsb-stage'),drift=el('div','jsb-drift');
    const clock=Clock(),sub=el('span','jsb-sub');
    const top=el('div','jsb-top',clock.root,sub);
    const credit=el('span','jsb-credit');

    // weather card
    const wxWhen=el('span','jsb-label'),wxTemp=el('span','jsb-wx-temp'),wxLine=el('span','jsb-wx-line'),wxOrb=el('i','jsb-wx-orb');
    const cWeather=el('div','jsb-card jsb-c-weather',wxOrb,wxWhen,wxTemp,wxLine);
    // now playing card
    const art=el('img','jsb-art');art.alt='';
    const npTitle=el('span','jsb-np-title'),npArtist=el('span','jsb-np-artist'),npBar=el('i');
    const cMusic=el('div','jsb-card jsb-c-music',art,el('div','jsb-np-text',el('span','jsb-label','Now playing'),npTitle,npArtist),el('div','jsb-bar',npBar));
    // lights card
    const lightsRoom=el('span','jsb-label'),rows=el('div','jsb-rows');
    const cLights=el('div','jsb-card jsb-c-lights',lightsRoom,rows);
    // headline card
    const newsPic=el('div','jsb-news-pic'),newsSrc=el('span','jsb-label jsb-news-src'),newsTitle=el('span','jsb-news-title');
    const newsText=el('div','jsb-news-text',newsSrc,newsTitle);
    const cNews=el('div','jsb-card jsb-c-news',newsPic,newsText);
    const cards=el('div','jsb-cards');
    const pager=el('div','jsb-pager',...SCENES.map(()=>el('i')));
    // The scene's name, for a few seconds after left or right, so a theme
    // worth keeping can be named: "Moon sea · 12 of 50".
    const label=el('div','jsb-name');

    drift.append(top,cards,credit,pager);stage.append(drift,label);
    root.append(backdrop,stage,el('div','jsb-night-red'),el('div','jsb-night-dim'));
    cLights.addEventListener('click',e=>e.stopPropagation());
    root.addEventListener('click',()=>opts.onWake?.());
    document.body.append(root);

    // ---------------------------------------------------------- layout
    const fit=()=>{const s=Math.min(innerWidth/1920,innerHeight/1080);stage.style.transform=`translate(-50%,-50%) scale(${s})`;};
    fit();addEventListener('resize',fit);
    // A still clock on a panel for hours marks it. Step a few pixels each
    // minute; a step is free, where a running animation made the TV lag.
    const step=()=>{const r=Math.random;drift.style.transform=themeBox.style.transform=`translate(${Math.round((r()-.5)*16)}px,${Math.round((r()-.5)*12)}px)`;};

    // ---------------------------------------------------------- fonts
    async function applyFont() {
      const f=FONTS[settings.font]||FONTS['Condensed bold'];
      root.style.setProperty('--clock-font',f[0]);root.style.setProperty('--clock-weight',f[1]);root.style.setProperty('--clock-style',f[2]);
      try {await document.fonts.load(`${f[2]} ${f[1]} 100px ${f[0]}`,'0123456789:');} catch {}
      const ctx=document.createElement('canvas').getContext('2d');ctx.font=`${f[2]} ${f[1]} 100px ${f[0]}`;
      let w=0;for(let d=0;d<10;d++) w=Math.max(w,ctx.measureText(String(d)).width);
      root.style.setProperty('--digit',(w/100*1.02).toFixed(3)+'em');
      root.style.setProperty('--colon',(Math.max(ctx.measureText(':').width/100,.18)+.04).toFixed(3)+'em');
    }

    // ---------------------------------------------------------- drawing
    function tick(roll) {
      const now=new Date(),h=now.getHours();
      const text=(h%12||12)+':'+String(now.getMinutes()).padStart(2,'0');
      if(text!==lastText || roll) {clock.set(text,h<12?'AM':'PM',roll);lastText=text;}
      sub.textContent=now.toLocaleDateString('en-US',{weekday:'long',month:'long',day:'numeric'});
      drawMusicBar();
    }
    function drawWeather() {
      const w=data.weather,h=new Date().getHours(),night=h<6||h>=18;
      wxOrb.className='jsb-wx-orb '+(night?'moon':'sun');
      wxWhen.textContent=w?.fresh===false?'Last forecast':night?'Tonight':'Now';
      wxTemp.textContent=w?Math.round(w.temp)+'°':'--°';
      wxLine.replaceChildren();
      if(w) wxLine.append(cap(w.sky),el('span','jsb-muted',Number.isFinite(w.low)?` · low ${Math.round(w.low)}°`:''));
    }
    function drawMusic() {
      const m=data.music;if(!m) return;
      if(art.getAttribute('src')!==m.art) art.src=m.art;
      npTitle.textContent=m.track||'';npArtist.textContent=m.artist||'';
      drawMusicBar();
    }
    function drawMusicBar() {
      const m=data.music;if(!m?.duration_ms) {npBar.style.width='0';return;}
      const at=(m.progress_ms||0)+Math.max(0,Date.now()-(m.at||Date.now()/1000)*1000);
      npBar.style.width=Math.min(100,at/m.duration_ms*100).toFixed(2)+'%';
    }
    function drawLights() {
      lightsRoom.textContent=(data.room||'Room')+' lights';
      rows.replaceChildren(...data.lights.slice(0,3).map(l=>{
        const value=lightValue(l);
        const dot=el('span','dot');
        if(l.on) css(dot,{background:l.color||'#ffa757','box-shadow':`0 0 10px ${l.color||'#ffa757'}`});
        const row=el('div','jsb-row'+(l.on?' lit':''),dot,el('span','name',l.name),el('span','value',value));
        row.addEventListener('click',e=>{e.stopPropagation();opts.onToggleLight?.(l.key);});
        return row;
      }));
    }
    function drawStory() {
      const list=data.headlines;if(!list.length) return;
      const h=list[story%list.length];
      postTheme();
      newsSrc.textContent=[h.source,ago(h.at)].filter(Boolean).join(' · ');
      newsTitle.textContent=h.title;
      cNews.classList.toggle('has-pic',!!h.photo);
      newsPic.style.backgroundImage=h.photo?url(h.photo):'none';
    }
    // The next headline: the old one fades down, the new one rises in.
    let storyTurn=null;
    function turnStory() {
      story++;
      if(!shown || !moves(newsText) || data.headlines.length<2) return drawStory();
      storyTurn?.forEach(a=>a.cancel());
      const out=[newsText,newsPic].map(n=>n.animate([{opacity:1},{opacity:0}],{duration:220,easing:EASE,fill:'forwards'}));
      storyTurn=out;
      out[0].finished.then(()=>{
        if(storyTurn!==out) return;
        drawStory();
        const back=[newsText.animate([{opacity:0,transform:'translateY(10px)'},{opacity:1,transform:'none'}],{duration:480,easing:EASE}),
          newsPic.animate([{opacity:0},{opacity:1}],{duration:640,easing:EASE})];
        for(const a of out) a.cancel();
        storyTurn=back;
      },()=>{});
    }
    // Only cards with something to say are shown, in this order. A card
    // that joins the row while the screensaver shows rises into its place.
    function drawCards() {
      const list=[cWeather];
      if(data.music?.art) list.push(cMusic);
      if(data.lights.length) list.push(cLights);
      if(data.headlines.length) list.push(cNews);
      const had=[...cards.children];
      if(had.length===list.length && had.every((c,i)=>c===list[i])) return;
      cards.replaceChildren(...list);
      if(shown) for(const c of list) if(!had.includes(c) && moves(c))
        c.animate([{opacity:0,transform:'translateY(28px)'},{opacity:1,transform:'none'}],{duration:520,easing:EASE}).finished.catch(()=>{});
    }
    function drawPhoto(force) {
      const list=data.photos;
      scenes.photos.classList.toggle('empty',!list.length);
      if(!list.length) {credit.textContent='';return;}
      let i=Math.floor(Date.now()/PHOTO_MS)%list.length;
      // A photo picked on the phone stays up until the screensaver is
      // started again without one.
      if(pinnedPhoto) {const at=list.findIndex(p=>p.src===pinnedPhoto);if(at>=0) i=at;}
      if(i===photoAt && !force) return;
      photoAt=i;const p=list[i],img=new Image();
      img.onload=()=>{
        if(data.photos[photoAt]?.src!==p.src) return;  // a newer pick won
        const back=photoFront===photoA?photoB:photoA;
        back.style.backgroundImage=url(p.src);
        back.classList.add('on');photoFront.classList.remove('on');photoFront=back;
        if(scene==='photos') credit.textContent=[p.title,p.credit].filter(Boolean).join(' · ');
      };
      img.src=p.src;
    }
    // The photo scene needs photos; the drawn ones always work.
    const available=()=>SCENES.filter(s=>s!=='photos' || data.photos.length);
    const isTheme=id=>themes.some(t=>t.id===id);
    const ring=()=>[...available(),...themes.map(t=>t.id)];

    // ---------------------------------------------------------- themes
    // The room as a theme's cards want it (design/screensavers/frame.js).
    function room() {
      const m=data.music,h=data.headlines.length?data.headlines[story%data.headlines.length]:null,w=data.weather;
      const at=m?.duration_ms?((m.progress_ms||0)+Math.max(0,Date.now()-(m.at||Date.now()/1000)*1000))/m.duration_ms:0;
      return {room:data.room,
        weather:w?{temp:w.temp,low:w.low,sky:cap(w.sky)}:null,
        music:m?.track?{track:m.track,artist:m.artist||'',art:m.art||'',progress:Math.min(1,at)}:null,
        lights:data.lights.slice(0,3).map(l=>({name:l.name,on:Boolean(l.on),color:l.color,value:lightValue(l)})),
        headline:h?{source:h.source||'',ago:ago(h.at),title:h.title,photo:h.photo||''}:null};
    }
    function postTheme() {
      frame?.contentWindow?.postMessage({room:room(),bare:root.classList.contains('bare')},location.origin);
    }
    function openTheme(id) {
      if(frame?.dataset.id===id) return;
      closeTheme();
      frame=el('iframe');frame.dataset.id=id;frame.tabIndex=-1;
      frame.setAttribute('aria-hidden','true');frame.setAttribute('scrolling','no');
      frame.addEventListener('load',postTheme);
      frame.src=BASE+id+'.html';
      themeBox.append(frame);
    }
    function closeTheme() {frame?.remove();frame=null;}
    function announce() {
      const t=themes.find(x=>x.id===scene);
      label.textContent=t?`${t.name} · ${themes.indexOf(t)+1} of ${themes.length}`:cap(scene);
      label.classList.add('on');clearTimeout(nameTimer);
      nameTimer=setTimeout(()=>label.classList.remove('on'),4000);
    }
    // A scene picked with left or right settles in from a touch closer while
    // it fades up. The automatic turn every few minutes only crossfades: a
    // long zoom under the glass cards is the kind of motion that made the
    // bedroom TV lag.
    const settling=new Map();
    function setScene(next,quick=false) {
      scene=available().includes(next)||isTheme(next)?next:'flow';sceneAt=Date.now();
      const themed=isTheme(scene),box=themed?themeBox:scenes[scene];
      root.classList.toggle('quick',quick);
      root.classList.toggle('themed',themed);
      if(shown && quick && moves(box) && !themed) {
        settling.get(scene)?.cancel();
        const a=box.animate([{transform:'scale(1.04)'},{transform:'none'}],{duration:900,easing:EASE});
        a.finished.catch(()=>{});settling.set(scene,a);
      }
      for(const s of SCENES) scenes[s].classList.toggle('on',s===scene);
      themeBox.classList.toggle('on',themed);
      if(themed && shown) openTheme(scene);else closeTheme();
      if(shown && quick) announce();
      [...pager.children].forEach((p,i)=>{p.classList.toggle('on',SCENES[i]===scene);p.hidden=!available().includes(SCENES[i]);});
      root.dataset.scene=scene;
      credit.textContent='';
      if(scene==='photos') drawPhoto(true);
      if(scene==='flow' && shown) flow.start();else flow.stop();
      if(scene==='smiski' && shown) smiski.start();else smiski.stop();
    }
    function turn() {
      if(pinnedScene || Date.now()-sceneAt<SCENE_MS) return;
      const list=available();setScene(list[(list.indexOf(scene)+1)%list.length]);
    }

    // ---------------------------------------------------------- the API
    const api={
      root,
      fonts:Object.keys(FONTS),scenes:SCENES,
      get showing() {return shown;},
      get scene() {return scene;},
      get settings() {return {...settings};},
      update(next={}) {
        data={...data,...next};
        data.photos=(data.photos||[]).filter(p=>p&&p.src);
        data.lights=data.lights||[];data.headlines=(data.headlines||[]).filter(h=>h&&h.title);
        // Fetch each story's picture now, so a card never turns over to a
        // blank square while its picture is still on the way.
        for(const h of data.headlines) if(h.photo && !warm.has(h.photo)) {const i=new Image();i.src=h.photo;warm.set(h.photo,i);}
        while(warm.size>12) warm.delete(warm.keys().next().value);
        drawWeather();drawMusic();drawLights();drawStory();drawCards();
        if(shown) {tick();if(scene==='photos') drawPhoto();if(!available().includes(scene) && !isTheme(scene)) setScene('flow');}
        postTheme();
      },
      configure(next={}) {
        if(next.font && FONTS[next.font]) settings.font=next.font;
        if(typeof next.night==='boolean') settings.night=next.night;
        root.classList.toggle('night',settings.night);
        save(settings);
        return applyFont().then(()=>{if(shown) tick(true);return api.settings;});
      },
      // With nothing passed the scenes take turns. `scene` keeps one up: a
      // scene, a theme's id, or one Smiski clip (smiski-day, smiski-night,
      // smiski-dark). `photo` keeps one picture up in the photo scene.
      show(pick={}) {
        const clip=HELD[pick.scene]||null,want=clip?'smiski':pick.scene;
        // Leaving Smiski stops it first, so letting go of a held clip does
        // not fetch the next one for a scene that is on its way out.
        if(want!=='smiski') smiski.stop();
        smiski.hold(clip);
        pinnedScene=SCENES.includes(want)||isTheme(want)?want:null;
        wanted=!pinnedScene && !themes.length && THEME_ID.test(want||'')?want:null;
        if((pick.photo||null)!==pinnedPhoto) {pinnedPhoto=pick.photo||null;photoAt=-1;}
        const wasShown=shown;shown=true;
        setScene(pinnedScene || (wasShown?scene:available()[Math.floor(Date.now()/SCENE_MS)%available().length]));
        if(wasShown) return;
        land();
        root.hidden=false;void root.offsetWidth;root.classList.add('on');root.classList.remove('bare');
        step();tick(true);drawCards();
        // Arriving: the picture dissolves in, then the clock rises, then the
        // cards one after another, then the dots. All of it ends in about
        // a second and a half.
        fly(top,[{opacity:0,transform:'translateY(18px)'},{opacity:1,transform:'none'}],{duration:700,delay:250,fill:'backwards'});
        [...cards.children].forEach((c,i)=>fly(c,[{opacity:0,transform:'translateY(36px)'},{opacity:1,transform:'none'}],
          {duration:620,delay:400+Math.min(i,4)*70,fill:'backwards'}));
        for(const n of [pager,credit]) fly(n,[{opacity:0},{opacity:1}],{duration:500,delay:700,fill:'backwards'});
        timers=[setInterval(()=>{tick();turn();},1000),
          setInterval(turnStory,STORY_MS),
          setInterval(()=>{if(scene==='photos') drawPhoto();},15000),setInterval(step,DRIFT_MS)];
      },
      hide() {
        if(!shown) return;
        shown=false;flow.stop();smiski.stop();timers.forEach(clearInterval);timers=[];
        // Leaving is quick: the clock lifts, the cards drop, the whole
        // screen fades in about a third of a second.
        land();settling.forEach(a=>a.cancel());settling.clear();
        fly(top,[{opacity:1,transform:'none'},{opacity:0,transform:'translateY(-14px)'}],{duration:240,fill:'forwards'});
        // Cards already put away with down stay away: no flash back to view.
        if(!root.classList.contains('bare')) fly(cards,[{opacity:1,transform:'none'},{opacity:0,transform:'translateY(22px)'}],{duration:240,fill:'forwards'});
        root.classList.remove('on');setTimeout(()=>{if(!shown) {root.hidden=true;land();closeTheme();}},360);
      },
      // Left and right change the scene and keep it; up and down hide or
      // show the cards. Anything else is not ours: the page wakes the TV.
      key(name) {
        if(!shown) return false;
        if(name==='left' || name==='right') {
          const list=ring(),i=list.indexOf(scene);
          pinnedScene=list[(i+(name==='right'?1:-1)+list.length)%list.length];setScene(pinnedScene,true);return true;
        }
        if(name==='up' || name==='down') {root.classList.toggle('bare',name==='down');postTheme();return true;}
        return false;
      },
      // The phone's Previous and Next (web/remote.js): the same walk as left
      // and right, answered with where it landed, so the phone can name it.
      step(dir) {
        if(!shown) return null;
        api.key(dir<0?'left':'right');
        return api.where();
      },
      where() {
        const list=ring(),t=themes.find(x=>x.id===scene);
        return {scene,name:t?t.name:cap(scene),n:list.indexOf(scene)+1,of:list.length};
      },
    };
    root.classList.toggle('night',settings.night);
    applyFont();drawWeather();drawCards();setScene('flow');
    return api;
  }

  window.JarvisStandby={mount,fonts:Object.keys(FONTS),scenes:SCENES,base:BASE};
})();
