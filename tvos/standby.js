// The screensaver both TVs share (design: design_handoff_livingroom_v2,
// "Standby", modelled on Apple's StandBy). Three views:
//   Widgets  a big clock card, and a card that flips between the weather,
//            what is playing, the room's lights and three headlines
//   Photos   a wallpaper drifting slowly, with the clock over it
//   Clock    one huge clock
// The page that loads this owns when it starts and stops; this file only
// draws. It reads nothing from the network: the page hands it the weather,
// the music, the photos, the lights and the headlines through update().
//
//   const saver = JarvisStandby.mount({onWake, onToggleLight});
//   saver.update({room, weather, music, photos, lights, headlines});
//   saver.show({view, card, photo}); saver.hide(); saver.key('left') -> true if it used the key
//   saver.configure({font, view, night})
//
// Left and right switch views, up and down flip the right card. Any other
// key is the page's to treat as "wake up".
(function() {
  'use strict';
  // name -> [family, weight, style, tracking]. Cell widths are measured
  // from the font itself once it loads, so no font clips or gapes.
  const FONTS={
    'Condensed bold':['"JSB Anton",sans-serif',400,'normal'],
    'Rounded bold':['"JSB Nunito",ui-rounded,sans-serif',900,'normal'],
    'Instrument Serif':['"JSB Instrument Serif",serif',400,'italic'],
    'Bricolage Grotesque':['"JSB Bricolage",sans-serif',700,'normal'],
    'Unbounded':['"JSB Unbounded",sans-serif',600,'normal'],
    'Big Shoulders':['"JSB Big Shoulders",sans-serif',800,'normal'],
    'Geist':['"JSB Geist",sans-serif',400,'normal'],
  };
  const VIEWS=['widgets','photos','clock'];
  const STACK_MS=30000,PHOTO_MS=3*60000,DRIFT_MS=60000;
  const KEY='jarvis-standby';

  const el=(tag,cls,...kids)=>{const n=document.createElement(tag);if(cls) n.className=cls;for(const k of kids) n.append(k);return n;};
  const css=(n,props)=>{for(const [k,v] of Object.entries(props)) n.style.setProperty(k,v);return n;};
  const rng=seed=>{let s=seed;return()=>(s=(s*16807)%2147483647)/2147483647;};
  const cap=s=>s?s.charAt(0).toUpperCase()+s.slice(1):'';

  function load() {try {return JSON.parse(localStorage.getItem(KEY)||'{}')||{};} catch {return {};}}
  function save(v) {try {localStorage.setItem(KEY,JSON.stringify(v));} catch {}}

  // ------------------------------------------------------------ the clock
  // Each digit is a one-em window over a column of 0 to 9. The column slides
  // to the digit with a slight overshoot, each one a little later than the
  // one before it.
  function Clock(withAmpm) {
    const root=el('span','jsb-clock'),digits=el('span','jsb-digits'),ampm=el('span','jsb-ampm');
    root.append(digits);if(withAmpm) root.append(ampm);
    let shape='',cols=[];
    return {
      root,ampm,
      set(text,roll) {
        const nextShape=text.replace(/\d/g,'0');
        if(nextShape!==shape) {
          shape=nextShape;cols=[];digits.replaceChildren();
          [...text].forEach((ch,i)=>{
            if(ch===':') return digits.append(el('span','jsb-colon',':'));
            const col=el('span','jsb-col');for(let d=0;d<10;d++) col.append(el('span','',String(d)));
            col.style.transitionDuration=(0.9+i*0.12)+'s';
            cols.push(col);digits.append(el('span','jsb-cell',col));
          });
          roll='fresh';
        }
        const nums=[...text].filter(ch=>ch!==':').map(Number);
        const place=()=>cols.forEach((col,i)=>{col.style.transform=`translateY(-${nums[i]}em)`;});
        if(roll) {
          // From zero, after a beat, the way the design opens.
          cols.forEach(col=>{col.style.transitionDuration='0s';col.style.transform='translateY(0)';});
          void digits.offsetWidth;
          cols.forEach((col,i)=>{col.style.transitionDuration=(0.9+i*0.12)+'s';});
          setTimeout(place,350);
        } else place();
      },
    };
  }

  // ------------------------------------------------------------ the sky
  function sky(n,seed,moon) {
    const r=rng(seed),box=el('div','jsb-sky');
    for(let i=0;i<n;i++) {
      const s=r()<.15?3:r()<.5?2:1.4;
      box.append(css(el('i','jsb-star'),{left:r()*100+'%',top:r()*78+'%',width:s+'px',height:s+'px',
        'animation-duration':(2.2+r()*4)+'s','animation-delay':(-r()*6)+'s'}));
    }
    box.append(css(el('i','jsb-shoot'),{width:moon.shoot+'px'}));
    const d=moon.d,m=css(el('div','jsb-moon'),{right:moon.right+'px',top:moon.top+'px',width:d+'px',height:d+'px'});
    m.append(css(el('i','halo'),{inset:(-d*.8)+'px'}),css(el('i','disc'),{'box-shadow':`0 0 ${d*.45}px rgb(255 236 200 / .45)`}),
      css(el('i','crater'),{left:'54%',top:'48%',width:d*.18+'px',height:d*.18+'px'}),
      css(el('i','crater'),{left:'26%',top:'60%',width:d*.11+'px',height:d*.11+'px'}));
    box.append(m,el('i','jsb-sun'));
    return box;
  }

  function mount(opts={}) {
    const settings={font:'Condensed bold',view:'widgets',night:false,...load()};
    let data={room:'',weather:null,music:null,photos:[],lights:[],headlines:[]};
    let view=VIEWS.indexOf(settings.view);if(view<0) view=0;
    let stack=0,stackKinds=[],shown=false,timers=[],photoAt=-1,lastText='',pinned=null;

    const root=el('div','jsb');root.hidden=true;root.setAttribute('aria-hidden','true');
    const stage=el('div','jsb-stage'),drift=el('div','jsb-drift');
    stage.append(drift);

    // view 1: widgets
    const clockW=Clock(false),subW=el('span','jsb-sub');
    const left=el('div','jsb-card left',clockW.root,subW);
    const right=el('div','jsb-card right'),pips=el('div','jsb-pips');
    const items={};
    // weather
    const wxSky=sky(60,5,{right:90,top:90,d:150,shoot:180});
    const wxWhen=el('span','jsb-label'),wxTemp=el('span','temp'),wxLine=el('span','line');
    items.weather=el('div','jsb-item',wxSky,el('div','jsb-wx',wxWhen,wxTemp,wxLine));
    items.weather.style.padding='0';
    // now playing
    const art=el('img','jsb-art');art.alt='';
    const npTitle=el('span','jsb-np-title'),npArtist=el('span','jsb-np-artist'),npBar=el('i');
    items.music=el('div','jsb-item',el('i','jsb-np-glow'),art,el('span','jsb-label jsb-np-label','Now playing · Spotify'),npTitle,npArtist,el('div','jsb-bar',npBar));
    // lights
    const lightsRoom=el('span','jsb-label'),rows=el('div','jsb-rows');
    items.lights=el('div','jsb-item',lightsRoom,el('span','jsb-lights-title','Lights'),rows);
    // headlines
    const news=el('div','jsb-news');
    items.headlines=el('div','jsb-item',el('span','jsb-label','Headlines'),news);
    for(const k of Object.keys(items)) right.append(items[k]);
    right.append(pips);
    right.addEventListener('click',e=>{if(!e.target.closest('.jsb-row')) flip(1);e.stopPropagation();});
    const widgets=el('section','jsb-view widgets',left,right);

    // view 2: photos
    const photoA=el('div','jsb-photo'),photoB=el('div','jsb-photo'),photoNone=el('div','jsb-photo-none');
    const clockP=Clock(false),subP=el('span','jsb-sub'),credit=el('span','jsb-credit');
    // The picture fills the whole screen whatever its shape, so it sits
    // outside the 16:9 stage; the clock and the credit stay on the stage.
    const backdrop=el('div','jsb-backdrop',photoNone,photoA,photoB,el('div','jsb-photo-shade'));
    const photos=el('section','jsb-view photos',el('div','jsb-photo-text',clockP.root,subP),credit);
    let photoFront=photoA;

    // view 3: clock
    const clockC=Clock(false),subC=el('span','jsb-sub');
    const big=el('section','jsb-view clock',subC,clockC.root);

    const views=[widgets,photos,big];
    const pager=el('div','jsb-pager',...VIEWS.map(()=>el('i')));
    drift.append(widgets,photos,big,pager);
    root.append(backdrop,stage);
    root.append(el('div','jsb-night'),el('div','jsb-night-dim'));
    root.addEventListener('click',e=>{if(!e.target.closest('.jsb-card.right')) opts.onWake?.();});
    document.body.append(root);

    // ---------------------------------------------------------- layout
    const fit=()=>{const s=Math.min(innerWidth/1920,innerHeight/1080);stage.style.transform=`translate(-50%,-50%) scale(${s})`;};
    fit();addEventListener('resize',fit);
    // A still clock on a panel for hours marks it. Step a few pixels each
    // minute; a step is free, where a running animation made the TV lag.
    const step=()=>{const r=Math.random;drift.style.transform=`translate(${Math.round((r()-.5)*16)}px,${Math.round((r()-.5)*12)}px)`;};

    // ---------------------------------------------------------- fonts
    async function applyFont() {
      const f=FONTS[settings.font]||FONTS['Condensed bold'];
      root.style.setProperty('--clock-font',f[0]);root.style.setProperty('--clock-weight',f[1]);root.style.setProperty('--clock-style',f[2]);
      try {await document.fonts.load(`${f[2]} ${f[1]} 100px ${f[0]}`,'0123456789:');} catch {}
      const ctx=document.createElement('canvas').getContext('2d');ctx.font=`${f[2]} ${f[1]} 100px ${f[0]}`;
      let w=0;for(let d=0;d<10;d++) w=Math.max(w,ctx.measureText(String(d)).width);
      const colon=ctx.measureText(':').width;
      root.style.setProperty('--digit',(w/100*1.02).toFixed(3)+'em');
      root.style.setProperty('--colon',(Math.max(colon/100,.18)+.04).toFixed(3)+'em');
    }

    // ---------------------------------------------------------- drawing
    function timeText(now) {
      const h=now.getHours()%12||12;return h+':'+String(now.getMinutes()).padStart(2,'0');
    }
    function tick(roll) {
      const now=new Date(),text=timeText(now);
      const date=now.toLocaleDateString('en-US',{weekday:'long',month:'long',day:'numeric'});
      const ampm=now.getHours()<12?'AM':'PM';
      if(text!==lastText || roll) {for(const c of [clockW,clockP,clockC]) c.set(text,roll);lastText=text;}
      subW.textContent=`${ampm} · ${date}`;
      subP.textContent=date;
      subC.textContent=date+(data.weather?` · ${Math.round(data.weather.temp)}° ${cap(data.weather.sky)}`:'');
      drawMusicBar();
    }
    function drawWeather() {
      const w=data.weather,h=new Date().getHours(),night=h<6||h>=18;
      wxSky.classList.toggle('day',!night);
      wxWhen.textContent=w?.fresh===false?'Last forecast':night?'Tonight':'Now';
      wxTemp.textContent=w?Math.round(w.temp)+'°':'--°';
      wxLine.replaceChildren();
      if(w) wxLine.append(cap(w.sky),el('span','jsb-muted',Number.isFinite(w.low)?` · low ${Math.round(w.low)}°`:''));
      else wxLine.append(el('span','jsb-muted','Forecast unavailable'));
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
      lightsRoom.textContent=data.room||'Lights';
      rows.replaceChildren(...data.lights.slice(0,3).map(l=>{
        const value=!l.on?'Off':l.dimmable===false||l.brightness==null?'On':Math.round(l.brightness)+'%';
        const dot=el('span','dot');
        if(l.on) css(dot,{background:l.color||'#ffa757','box-shadow':`0 0 14px ${l.color||'#ffa757'}`});
        const row=el('div','jsb-row'+(l.on?' lit':''),dot,el('span','name',l.name),el('span','value',value),el('span','jsb-toggle',el('i')));
        row.addEventListener('click',e=>{e.stopPropagation();opts.onToggleLight?.(l.key);});
        return row;
      }));
    }
    function drawNews() {
      const ago=at=>{if(!at) return '';const m=Math.max(1,Math.round((Date.now()/1000-at)/60));return m<60?`${m} min ago`:m<1440?`${Math.round(m/60)} hr ago`:`${Math.round(m/1440)} d ago`;};
      news.replaceChildren(...data.headlines.slice(0,3).map(h=>el('div','jsb-story',
        el('span','src',[h.source,ago(h.at)].filter(Boolean).join(' · ')),el('span','title',h.title))));
    }
    // Only what has something to say goes in the stack; the weather always
    // does, so the card is never empty.
    function drawStack() {
      const current=stackKinds[stack];
      stackKinds=['weather'];
      if(data.music?.art) stackKinds.push('music');
      if(data.lights.length) stackKinds.push('lights');
      if(data.headlines.length) stackKinds.push('headlines');
      stack=Math.max(0,stackKinds.indexOf(current));
      for(const [k,n] of Object.entries(items)) n.classList.toggle('on',k===stackKinds[stack]);
      pips.replaceChildren(...stackKinds.map((_,i)=>el('i',i===stack?'on':'')));
      pips.hidden=stackKinds.length<2;
    }
    function flip(by) {
      if(stackKinds.length<2) return;
      stack=(stack+by+stackKinds.length)%stackKinds.length;drawStack();
    }
    function drawPhoto(force) {
      const list=data.photos;
      photoNone.hidden=list.length>0;
      if(!list.length) {credit.textContent='';return;}
      // A photo picked on the phone stays up until the screensaver is
      // started again without one.
      let i=Math.floor(Date.now()/PHOTO_MS)%list.length;
      if(pinned) {const at=list.findIndex(p=>p.src===pinned);if(at>=0) i=at;}
      if(i===photoAt && !force) return;
      photoAt=i;const p=list[i],img=new Image();
      img.onload=()=>{
        if(data.photos[photoAt]?.src!==p.src) return;  // a newer pick won
        const back=photoFront===photoA?photoB:photoA;
        back.style.backgroundImage=`url("${p.src.replace(/"/g,'%22')}")`;
        back.classList.add('on');photoFront.classList.remove('on');photoFront=back;
        credit.textContent=[p.title,p.credit].filter(Boolean).join(' · ');
      };
      img.src=p.src;
    }
    function drawView() {
      views.forEach((v,i)=>v.classList.toggle('on',i===view));
      backdrop.classList.toggle('on',VIEWS[view]==='photos');
      [...pager.children].forEach((p,i)=>p.classList.toggle('on',i===view));
      if(VIEWS[view]==='photos') drawPhoto();
    }

    // ---------------------------------------------------------- the API
    const api={
      root,
      fonts:Object.keys(FONTS),
      get showing() {return shown;},
      get view() {return VIEWS[view];},
      get card() {return stackKinds[stack];},
      get settings() {return {...settings,view:VIEWS[view]};},
      update(next={}) {
        data={...data,...next};
        data.photos=(data.photos||[]).filter(p=>p&&p.src);
        data.lights=data.lights||[];data.headlines=(data.headlines||[]).filter(h=>h&&h.title);
        drawWeather();drawMusic();drawLights();drawNews();drawStack();
        if(shown) {tick();if(VIEWS[view]==='photos') drawPhoto();}
      },
      configure(next={}) {
        if(next.font && FONTS[next.font]) settings.font=next.font;
        if(next.view && VIEWS.includes(next.view)) {settings.view=next.view;view=VIEWS.indexOf(next.view);drawView();}
        if(typeof next.night==='boolean') settings.night=next.night;
        root.classList.toggle('night',settings.night);
        save(settings);
        return applyFont().then(()=>{if(shown) tick(true);return api.settings;});
      },
      // With nothing passed it opens on the saved view. `view`, `card` and
      // `photo` open a particular one, for a scene picked on the phone.
      show(pick={}) {
        view=Math.max(0,VIEWS.indexOf(VIEWS.includes(pick.view)?pick.view:settings.view));
        if((pick.photo || null)!==pinned) {pinned=pick.photo || null;photoAt=-1;}
        drawStack();
        if(pick.card && stackKinds.includes(pick.card)) {stack=stackKinds.indexOf(pick.card);drawStack();}
        drawView();
        if(shown) return;
        shown=true;root.hidden=false;void root.offsetWidth;root.classList.add('on');
        step();tick(true);
        timers=[setInterval(()=>tick(),1000),setInterval(()=>flip(1),STACK_MS),
          setInterval(()=>{if(VIEWS[view]==='photos') drawPhoto();},15000),setInterval(step,DRIFT_MS)];
      },
      hide() {
        if(!shown) return;
        shown=false;timers.forEach(clearInterval);timers=[];
        root.classList.remove('on');setTimeout(()=>{if(!shown) root.hidden=true;},700);
      },
      // Left and right switch views, up and down flip the card. Anything
      // else is not ours: the page wakes the TV.
      key(name) {
        if(!shown) return false;
        if(name==='left' || name==='right') {view=Math.max(0,Math.min(VIEWS.length-1,view+(name==='right'?1:-1)));drawView();return true;}
        if((name==='up' || name==='down') && VIEWS[view]==='widgets') {flip(name==='down'?1:-1);return true;}
        return name==='up' || name==='down';
      },
    };
    root.classList.toggle('night',settings.night);
    applyFont();drawWeather();drawStack();drawView();
    return api;
  }

  window.JarvisStandby={mount,fonts:Object.keys(FONTS),views:VIEWS};
})();
