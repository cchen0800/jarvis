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
//   saver.update({room, weather, music, photos, lights, headlines, suggestions});
//   saver.show({scene, photo}); saver.hide(); saver.key('left') -> true if used
//   saver.configure({font, night})
//
// Left and right change the scene, and it then stays. Up and down hide and
// show the cards. Any other key is the page's to treat as "wake up".
// A living city (themes 79 to 83) takes Up to look closer, and then the
// arrows, OK and Back, until Back or 40 quiet seconds give them back.
//
// Coming up and going away is one move in two directions, and the clock is
// its hinge (Chris, 2026-10-04: "a really nice, beautiful one"). Both home
// screens keep a small clock at the top left. The big clock here is the same
// clock: it grows out of the small one as the picture dissolves over the
// home screen, and shrinks back onto it on a wake. The home screen itself
// holds still under the picture (Chris, 2026-10-05: "the tiles, they don't
// stay put"). A page that wants this says where its clock is, and which
// parts sit beside it, in the big clock's way:
//
//   JarvisStandby.mount({home:()=>({clock, parts, whole}), ...})
//   JarvisStandby.digits(clock, '9:41')   // draw the home clock in our cells
//
// `whole` is the home screen as one thing. It is used only when the picture
// is see-through and so cannot cover the home screen: the home screen then
// fades as one, in its place.
//
// Without `home` the picture still dissolves and the clock rises in.
//
// After the five scenes, left and right walk on through the fifty designed
// themes (design/screensavers, served beside this file at themes/). A theme
// is a whole page with its own clock and cards, so it runs in a frame over
// the backdrop and this file's clock and cards step aside. Only one theme
// ever draws. The automatic turn stays on the five scenes.
//
// A theme keeps running under the home screen (Chris, 2026-10-04: the
// themes carry on inside the Minimal app, for continuity). Its frame sits
// in a layer under the page, not inside the screensaver, so the screensaver
// coming and going never restarts it. The page says when the home screen is
// up with the phone's pick (`rest`), and when an app covers it (`pause`):
//
//   saver.rest({scene})   the home screen shows; run this theme under it
//   saver.pause(true)     an app covers the home screen; stop drawing
//   mount({onUnder(id)})  told when a theme comes under the page, or goes
//   mount({onThemeFault(info)})  told when a theme stopped drawing, and
//                         what was done: {theme, why, did, faults, beat}
//                         (see "the watchdog")
//   saver.health()        what the watchdog knows now
//
// The five scenes stay under the home screen too (Chris, 2026-10-09: "themes
// match when the screen is unlocked"). On a wake the Smiski clip, the flow
// of light, the aurora, the sky or the photo does not dissolve away: the
// screensaver drops behind the page (`.jsb.rested`) with its clock and
// cards gone, and the home screen fades in over the same picture. `onUnder`
// is then told the scene's name.
//
// A theme says what type its clock is set in ({type} from frame.js). While
// that theme runs under the page, the page's home clock and date wear the
// same type and ink: `html.jsb-typed` and the --theme-* variables on the
// root element, with the theme's web font loaded into the page. Dark ink
// adds `html.jsb-ink-dark`, for a light shade behind it.
(function() {
  'use strict';
  // name -> [family, weight, style].
  const FONTS={
    'Condensed bold':['"JSB Anton",sans-serif',400,'normal'],
    'Rounded bold':['"JSB Nunito",ui-rounded,sans-serif',900,'normal'],
    'Instrument Serif':['"JSB Instrument Serif",serif',400,'italic'],
    'Bricolage Grotesque':['"JSB Bricolage",sans-serif',700,'normal'],
    'Unbounded':['"JSB Unbounded",sans-serif',600,'normal'],
    'Big Shoulders':['"JSB Big Shoulders",sans-serif',800,'normal'],
    'Geist':['"JSB Geist",sans-serif',400,'normal'],
  };
  // How wide a digit's cell and the colon's cell are in each of those
  // fonts, in ems: the widest digit plus 2 percent, and the colon plus .04.
  // They are written down, not measured on the TV. A measure taken before
  // the font had loaded gave cells for the stand-in font, and they stayed
  // until the page restarted: the two clocks then had cells of two widths,
  // and the time jumped when one took over from the other (2026-10-05, 1
  // start in 5 in the bedroom TV's engine). A test measures every font
  // against this list.
  const CELLS={
    'JSB Anton 400 normal':['0.504em','0.282em'],
    'JSB Nunito 900 normal':['0.612em','0.312em'],
    'JSB Instrument Serif 400 italic':['0.470em','0.339em'],
    'JSB Bricolage 700 normal':['0.617em','0.267em'],
    'JSB Unbounded 600 normal':['0.935em','0.359em'],
    'JSB Big Shoulders 800 normal':['0.490em','0.279em'],
    'JSB Geist 400 normal':['0.676em','0.337em'],
  };
  const firstFamily=family=>String(family).split(',')[0].trim().replace(/^["']|["']$/g,'');
  const SCENES=['smiski','flow','aurora','sky','photos'];
  // Their names, as the phone's Settings page and Themes page say them.
  const SCENE_NAMES={smiski:'Smiski',flow:'Flow',aurora:'Aurora',sky:'Outside',photos:'Photos'};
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
  // For the two moves nobody waits on, the picture coming up and the clock
  // growing: slow to start and slow to stop.
  const SWELL='cubic-bezier(.65,0,.35,1)';
  // A dissolve: nearly even, soft at both ends.
  const FADE='cubic-bezier(.37,0,.63,1)';
  // The clock shrinking on a wake: a soft start, then a long glide down.
  // The bedroom TV draws 30 pictures a second, and a curve that is off at
  // once covers a sixth of the way in its first two: that read as a jump.
  const SETTLE='cubic-bezier(.3,.1,.2,1)';
  // How long the screensaver takes to go on a wake, in milliseconds.
  const AWAY_MS=1000;
  // The row of apps on a wake: when the first tile starts, how long each
  // takes, the beat between two, and how many move (the rest are off the
  // screen). The last lands about 1.6 s after the press.
  const RISE_AT=220,RISE_MS=820,RISE_STEP=60,RISE_MAX=10;
  const calm=()=>matchMedia('(prefers-reduced-motion: reduce)').matches;
  const able=n=>Boolean(n && n.animate && !document.hidden);
  const moves=n=>able(n) && !calm();
  const laidOut=n=>Boolean(n && n.getClientRects && n.getClientRects().length);

  // How wide the widest digit and the colon are in a font, in ems. Every
  // digit gets a cell that wide, so the clock never changes width. Only a
  // font that is not in the list is measured.
  function widths(style,weight,family) {
    const known=CELLS[`${firstFamily(family)} ${weight} ${style}`];
    if(known) return {digit:known[0],colon:known[1]};
    const ctx=document.createElement('canvas').getContext('2d');ctx.font=`${style} ${weight} 100px ${family}`;
    let w=0;for(let d=0;d<10;d++) w=Math.max(w,ctx.measureText(String(d)).width);
    return {digit:(w/100*1.02).toFixed(3)+'em',colon:(Math.max(ctx.measureText(':').width/100,.18)+.04).toFixed(3)+'em'};
  }
  // A home screen's small clock, drawn in the same cells as the big one.
  // The big clock can then sit exactly on it, and no digit jumps when one
  // takes over from the other. The page calls this where it set the text.
  const seats=new WeakSet();
  function fitSeat(node) {
    const c=getComputedStyle(node),w=widths(c.fontStyle,c.fontWeight,c.fontFamily);
    node.style.setProperty('--digit',w.digit);node.style.setProperty('--colon',w.colon);
    return c;
  }
  function drawDigits(node,text) {
    if(!node) return;
    // A theme under the page can change the clock's type, so the cells are
    // measured again whenever the font is not the one they were cut for.
    const c=getComputedStyle(node),font=`${c.fontStyle} ${c.fontWeight} ${c.fontFamily}`;
    if(!seats.has(node) || node.dataset.font!==font) {
      seats.add(node);seated.add(node);node.classList.add('jsb-digits');node.dataset.font=font;
      fitSeat(node);
      // Measured again once the font itself is here, not its stand-in.
      document.fonts?.load?.(`${c.fontStyle} ${c.fontWeight} 100px ${c.fontFamily}`,'0123456789:').then(()=>fitSeat(node),()=>{});
    }
    if(node.dataset.time===text) return;
    node.dataset.time=text;
    node.replaceChildren(...[...String(text)].map(ch=>el('span',ch===':'?'jsb-colon':'jsb-cell',ch)));
  }

  // What a sky is, from the words of a forecast ("partly cloudy", "light
  // rain"), and whether it is night. The same reading as a theme's
  // (design/screensavers/frame.js, Frame.sky).
  const SKY_KINDS=[[/thunder|storm/,'storm'],[/snow|sleet|flurr|freezing/,'snow'],[/rain|drizzle|shower/,'rain'],
    [/fog|mist|haze|smoke/,'fog'],[/partly|mostly/,'partly'],[/cloud|overcast|unsettled/,'cloud']];
  const skyKind=text=>{const t=String(text||'').toLowerCase();for(const [re,k] of SKY_KINDS) if(re.test(t)) return k;return 'clear';};
  // One drawn icon for each sky, 24 units square. Lines only: the colour
  // and the weight are in standby.css (.jsb-ic).
  const CLOUD='M7 15.5h10.2a4.3 4.3 0 0 0 .5-8.57A6 6 0 0 0 6.1 8 3.8 3.8 0 0 0 7 15.5z';
  const SKY_ICONS={
    clear:['M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z','M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4'],
    moon:['M20 14.2A8 8 0 1 1 9.8 4a6.3 6.3 0 0 0 10.2 10.2z'],
    partly:['M8 3v1.5M3.2 5.2l1 1M2 10h1.5M12.8 5.2l-1 1M5.2 11.5a3.6 3.6 0 0 1 6.3-3.3','M9.5 20h8a3.5 3.5 0 0 0 .4-6.98A5 5 0 0 0 8.4 14 3 3 0 0 0 9.5 20z'],
    cloud:['M7 18.5h10.2a4.3 4.3 0 0 0 .5-8.57A6 6 0 0 0 6.1 11 3.8 3.8 0 0 0 7 18.5z'],
    rain:[CLOUD,'M8.5 18.5l-1 2.5M12.5 18.5l-1 2.5M16.5 18.5l-1 2.5'],
    storm:[CLOUD,'M12.5 17l-2 3h3l-2 3'],
    snow:[CLOUD,'M8 19h.01M12 19h.01M16 19h.01M10 22h.01M14 22h.01'],
    fog:[CLOUD,'M5 19h14M7.5 22h9']};
  const SVG='http://www.w3.org/2000/svg';
  function skyIcon(kind) {
    const svg=document.createElementNS(SVG,'svg');
    svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('class','jsb-ic '+kind);svg.setAttribute('aria-hidden','true');
    for(const d of SKY_ICONS[kind]||SKY_ICONS.cloud) {const path=document.createElementNS(SVG,'path');path.setAttribute('d',d);svg.append(path);}
    return svg;
  }
  const ago=at=>{if(!at) return '';const m=Math.max(1,Math.round((Date.now()/1000-at)/60));return m<60?`${m} min ago`:m<1440?`${Math.round(m/60)} hr ago`:`${Math.round(m/1440)} d ago`;};
  const lightValue=l=>!l.on?'Off':l.dimmable===false||l.brightness==null?'On':Math.round(l.brightness)+'%';
  // The list of themes is a script beside them (themes.js sets
  // window.THEMES), loaded once, the first time a screensaver is made.
  // Newest first, the phone's order (homectl/wallpapers.py): a new theme
  // goes at the end of themes.js, so the list is read from the end.
  // `fresh` reads the list again, past the cache: a TV page loaded before a
  // theme was made does not know it (Petal orb, 2026-11-06: the bedroom's
  // pick, unknown to a page from 11-04, so it turned through the old scenes).
  function loadThemes(done,fresh=false) {
    const ready=()=>done((window.THEMES||[]).filter(t=>t&&THEME_ID.test(t.id)&&t.id!=='00-example')
      .map(t=>({id:t.id,name:String(t.name||t.id)})).reverse());
    if(window.THEMES && !fresh) return ready();
    if(!BASE.includes('themes/')) return;
    const s=document.createElement('script');s.src=BASE+'themes.js'+(fresh?'?t='+Date.now():'');s.onload=ready;document.head.append(s);
  }

  // ------------------------------------------------------------ type
  // The type a theme's clock is set in (frame.js says it), worn by the
  // page's home clock and date while that theme runs under the page. A face
  // the TVs carry in fonts/ is drawn from there; any other comes from
  // Google Fonts, the way the theme itself loaded it.
  const LOCAL={'Anton':'JSB Anton','Nunito':'JSB Nunito','Instrument Serif':'JSB Instrument Serif','Bricolage Grotesque':'JSB Bricolage',
    'Unbounded':'JSB Unbounded','Big Shoulders Display':'JSB Big Shoulders','Geist':'JSB Geist'};
  function cleanFace(f) {
    if(!f || typeof f!=='object') return null;
    const family=firstFamily(f.family||'');
    if(!/^[A-Za-z0-9 -]{1,48}$/.test(family)) return null;
    const weight=Math.round(Number(f.weight)/100)*100;
    return {family,weight:weight>=100 && weight<=900?weight:400,style:f.style==='italic'?'italic':'normal',
      spacing:/^(-?\d{0,2}(\.\d{1,4})?(em|px)|normal)$/.test(String(f.spacing||''))?String(f.spacing):'normal',
      caps:f.caps==='uppercase' || f.caps==='lowercase'?f.caps:'none',
      color:/^rgba?\(\d{1,3}, \d{1,3}, \d{1,3}(, (0|1|0?\.\d{1,4}))?\)$/.test(String(f.color||''))?f.color:''};
  }
  // How light a colour is, 0 to 1. A clock in dark ink needs light behind it.
  function lightness(color) {
    const v=String(color).match(/\d+(\.\d+)?/g);
    return v?(.2126*v[0]+.7152*v[1]+.0722*v[2])/255:1;
  }
  const stack=f=>[`"${f.family}"`,...(LOCAL[f.family]?[`"${LOCAL[f.family]}"`]:[]),'"JSB Geist"','sans-serif'].join(',');
  const FONT_CSS=/^https:\/\/fonts\.googleapis\.com\/css2?\?[A-Za-z0-9_.,:;@&=+%-]{1,600}$/,linked=new Set();
  function linkFonts(list) {
    for(const href of (Array.isArray(list)?list:[]).slice(0,4)) {
      if(typeof href!=='string' || !FONT_CSS.test(href) || linked.has(href)) continue;
      linked.add(href);
      const l=document.createElement('link');l.rel='stylesheet';l.href=href;document.head.append(l);
    }
  }
  // Every home clock drawn in our cells, so a change of type cuts new ones.
  const seated=new Set();
  function refitSeats() {
    for(const n of seated) {
      if(!n.isConnected) {seated.delete(n);continue;}
      const c=getComputedStyle(n);n.dataset.font=`${c.fontStyle} ${c.fontWeight} ${c.fontFamily}`;fitSeat(n);
    }
  }
  let worn='';
  function wear(type) {
    const top=document.documentElement,clock=cleanFace(type?.clock),text=cleanFace(type?.text)||clock,ampm=cleanFace(type?.ampm);
    const key=clock?JSON.stringify([clock,text,ampm?.caps]):'';
    if(key===worn) return;
    worn=key;
    top.classList.toggle('jsb-typed',Boolean(clock));
    // A theme in dark ink (Under the sky's sea blue) has light behind its
    // words, so the home screen trades its dark shade for a light one.
    top.classList.toggle('jsb-ink-dark',Boolean(clock?.color) && lightness(clock.color)<.45);
    const PARTS=['font','weight','style','spacing','caps','color'];
    top.style.removeProperty('--theme-ampm-caps');
    if(!clock) {
      for(const k of ['clock','text']) for(const p of PARTS) top.style.removeProperty(`--theme-${k}-${p}`);
      top.style.removeProperty('--theme-clock-scale');
      return refitSeats();
    }
    if(ampm) top.style.setProperty('--theme-ampm-caps',ampm.caps);
    linkFonts(type.css);
    for(const [k,f] of [['clock',clock],['text',text]]) {
      top.style.setProperty(`--theme-${k}-font`,stack(f));top.style.setProperty(`--theme-${k}-weight`,String(f.weight));
      top.style.setProperty(`--theme-${k}-style`,f.style);top.style.setProperty(`--theme-${k}-spacing`,f.spacing);
      top.style.setProperty(`--theme-${k}-caps`,f.caps);
      if(f.color) top.style.setProperty(`--theme-${k}-color`,f.color);else top.style.removeProperty(`--theme-${k}-color`);
    }
    // A wide face is set smaller, so the time keeps about the width the
    // home screen made room for.
    const fit=()=>{const w=parseFloat(widths(clock.style,clock.weight,stack(clock)).digit)||.6;
      top.style.setProperty('--theme-clock-scale',Math.min(1,.7/w).toFixed(3));refitSeats();};
    fit();
    document.fonts?.load?.(`${clock.style} ${clock.weight} 100px ${stack(clock)}`,'0123456789:').then(()=>{if(worn===key) fit();},()=>{});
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
      root,digits,ampm,
      // `how`: 'roll' opens from zero, 'snap' is there at once (the clock
      // is growing out of the home screen's, which already says the time),
      // and nothing slides each digit to its new place.
      set(text,period,how) {
        ampm.textContent=period;
        const nextShape=text.replace(/\d/g,'0');
        if(nextShape!==shape) {
          shape=nextShape;cols=[];digits.replaceChildren();
          [...text].forEach(ch=>{
            if(ch===':') return digits.append(el('span','jsb-colon',':'));
            const col=el('span','jsb-col');for(let d=0;d<10;d++) col.append(el('span','',String(d)));
            cols.push(col);digits.append(el('span','jsb-cell',col));
          });
          how=how||'roll';
        }
        const nums=[...text].filter(ch=>ch!==':').map(Number);
        const place=()=>cols.forEach((col,i)=>{col.style.transitionDuration=(0.9+i*0.12)+'s';col.style.transform=`translateY(-${nums[i]}em)`;});
        if(how==='snap') cols.forEach((col,i)=>{col.style.transitionDuration='0s';col.style.transform=`translateY(-${nums[i]}em)`;});
        else if(how) {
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

  // Smiski Island (design/village/game/HOW.md, "The message the TV page
  // takes"). While theme 78 is on the screen, the saved island is read every
  // ISLAND_EVERY and handed to it. With any other theme, under an app, or in
  // a room that gives no `read`, nothing is read at all.
  const ISLAND_THEME='78-smiski-town',ISLAND_EVERY=5000;
  function islandFeed({read,post,later=setTimeout,stop=clearTimeout}) {
    let on=null,timer=null,round=0;
    async function go(mine) {
      timer=null;
      try {const m=await read();if(mine===round && m && typeof m==='object') post(m);} catch {}
      if(mine===round) timer=later(()=>go(mine),ISLAND_EVERY);
    }
    return {theme(id) {
      const next=read && id===ISLAND_THEME?id:null;
      if(next===on) return;
      on=next;round++;stop(timer);timer=null;
      if(on) go(round);
    }};
  }

  function mount(opts={}) {
    const settings={font:'Condensed bold',night:false,...load()};
    delete settings.layout;
    let data={room:'',weather:null,music:null,photos:[],lights:[],headlines:[],suggestions:[]};
    const warm=new Map();
    let themes=[],frame=null,nameTimer=0,island=null;
    let shown=false,scene='flow',pinnedScene=null,sceneAt=0,timers=[],pinnedPhoto=null,photoAt=-1,story=0,lastText='';
    // A theme asked for before the list of themes has loaded comes up as
    // soon as the list is here.
    let wanted=null,askedFor='';
    const tookThemes=list=>{
      themes=list;
      if(wanted && isTheme(wanted)) {pinnedScene=wanted;setScene(wanted);}
      wanted=null;
    };
    loadThemes(tookThemes);
    // A theme picked that the list does not have: read the list again, once
    // for each id, and put it up when it comes.
    const fetchWanted=()=>{if(wanted && themes.length && askedFor!==wanted) {askedFor=wanted;loadThemes(tookThemes,true);}};
    // The moves now running, by the thing that moves: `own` is this file's
    // clock, cards and picture, `home` is the page's home screen. Each thing
    // goes between its own style and a `pose` away from it. One caught on
    // its way starts from where it is now, so a wake in the middle of
    // falling asleep (or the reverse) turns round on the spot.
    const flights={own:new Map(),home:new Map()};
    const drop=(side,n)=>{flights[side].get(n)?.a.cancel();flights[side].delete(n);};
    const land=side=>{for(const n of [...flights[side].keys()]) drop(side,n);};
    // A move is many parts, and they must start as one. The bedroom TV
    // (WebKit, 4K, 30 pictures a second) showed two faults when they did
    // not: a part that started late lost its first frames and jumped, and
    // the first picture took so long to draw that the move was under way
    // before it was seen. So a part that waits its turn has the wait inside
    // its frames, never as a delay: every part is then moving from the
    // first moment, and the screen's own clock runs all of them together.
    // And every part is made held on its first frame. `release` starts
    // them together once that frame is on the screen.
    let batch=null,run=0;
    const hold=()=>{batch=[];return ++run;};
    function release(mine,started,done) {
      const list=batch||[];batch=null;
      let went=false;
      const go=()=>{
        if(went) return;went=true;clearTimeout(late);
        // A part that a newer move did not take over still runs: nothing
        // is ever left held.
        for(const a of list) if(a.playState==='paused') a.play();
        if(mine===run) started?.();
      };
      // The first frame draws the held picture; the second comes once it
      // is on the screen. A page that has stopped drawing still lets go.
      const late=setTimeout(go,300);
      requestAnimationFrame(()=>requestAnimationFrame(go));
      if(done) Promise.allSettled(list.map(a=>a.finished)).then(()=>{if(mine===run) done();});
    }
    const styleOf=(n,keys)=>{const c=getComputedStyle(n);return Object.fromEntries(keys.map(k=>[k,c[k]]));};
    const REST={opacity:'1',transform:'none'};
    function fly(side,n,pose,arriving,{duration,delay=0,easing=EASE}) {
      const map=flights[side],was=map.get(n);
      // Only what the pose names is touched (and what the move it replaces
      // touched), so a thing that only fades keeps its own place free.
      const keys=[...new Set([...Object.keys(pose),...(was?was.keys:[])])];
      // Caught on its way, it starts from where it is now.
      let from=null;
      if(was) {from=styleOf(n,keys);was.a.cancel();}
      // Both ends of every move are written down: where it is, and where it
      // goes. A frame left for the browser to work out is wrong on the
      // bedroom TV: when the thing's style changes on the way (the row of
      // cards is switched on just before its turn), WebKit works the frame
      // out again from the moving value. The thing then stops where it is
      // and jumps to its place at the end (2026-10-05: each card popped
      // in). At rest every part of this file is solid and in its place; a
      // part of the home screen is read, with no move of ours on it.
      const own=side==='own'?Object.fromEntries(keys.map(k=>[k,REST[k]])):styleOf(n,keys);
      const first=arriving?(from||pose):(from||own),last=arriving?own:pose;
      const total=delay+duration,at=delay/total;
      // A part that waits its turn holds its first frame until then.
      const frames=delay?[{offset:0,...first},{offset:at,...first,easing},{offset:1,...last}]
        :[{offset:0,...first,easing},{offset:1,...last}];
      const a=n.animate(frames,{duration:total,easing:'linear',fill:'both'});
      if(batch) {a.pause();batch.push(a);}
      // It holds its last frame until its move lands it: one that left,
      // until the screensaver is put away; one that arrived, until every
      // part has, so the page redraws once and after the motion.
      map.set(n,{a,keys});
      return a;
    }

    const root=el('div','jsb');root.hidden=true;root.setAttribute('aria-hidden','true');

    // the scenes fill the whole screen, whatever its shape
    const flow=flowScene(()=>shown && scene==='flow'),smiski=smiskiScene();
    const photoA=el('div','jsb-photo'),photoB=el('div','jsb-photo');let photoFront=photoA;
    const scenes={smiski:smiski.box,flow:flow.box,aurora:auroraScene(),sky:skyScene(),
      photos:el('div','jsb-scene jsb-photos',el('div','jsb-photo-none'),photoA,photoB)};
    const themeBox=el('div','jsb-scene jsb-theme');
    // The layer under the page that holds a theme's frame. The page is
    // see-through where a theme runs (tvos/os.css, body.under).
    const under=el('div','jsb-under');under.hidden=true;under.setAttribute('aria-hidden','true');
    document.body.prepend(under);
    const backdrop=el('div','jsb-backdrop',...SCENES.map(s=>scenes[s]),themeBox,el('div','jsb-shade'));
    // The veil is what dissolves over the home screen; the backdrop inside
    // it is what settles. Two boxes, so each has its own time.
    const veil=el('div','jsb-veil',backdrop);

    // the clock and the cards sit on a 1920x1080 stage, scaled to fit
    const stage=el('div','jsb-stage'),drift=el('div','jsb-drift');
    const clock=Clock(),sub=el('span','jsb-sub');
    const top=el('div','jsb-top',clock.root,sub);
    const credit=el('span','jsb-credit');

    // weather card
    const wxWhen=el('span','jsb-label'),wxTemp=el('span','jsb-wx-temp'),wxLine=el('span','jsb-wx-line'),wxOrb=el('i','jsb-wx-orb');
    // The days to come stand in the same card, at its right (drawWeather).
    const wxDays=el('div','jsb-wx-days');
    const cWeather=el('div','jsb-card jsb-c-weather',el('div','jsb-wx-now',wxOrb,wxWhen,wxTemp,wxLine),wxDays);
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
    // The side panel, at the top right: what Jarvis would say unasked
    // ("For you", homectl/suggest.py). It stands over a scene of ours and
    // over a theme alike. The weather and the news are never in a panel:
    // every theme shows them its own way (Chris, 2026-10-12).
    const fyRows=el('div','jsb-fy-rows');
    const pForYou=el('div','jsb-panel jsb-p-foryou',el('span','jsb-label','For you'),fyRows);
    const side=el('div','jsb-side');
    const pager=el('div','jsb-pager',...SCENES.map(()=>el('i')));
    // The scene's name, for a few seconds after left or right, so a theme
    // worth keeping can be named: "Moon sea · 12 of 50".
    const label=el('div','jsb-name');

    drift.append(top,cards,side,credit,pager);stage.append(drift,label);
    const nightLayers=[el('div','jsb-night-red'),el('div','jsb-night-dim')];
    root.append(veil,stage,...nightLayers);
    cLights.addEventListener('click',e=>e.stopPropagation());
    root.addEventListener('click',()=>opts.onWake?.());
    document.body.append(root);

    // ---------------------------------------------------------- layout
    const fit=()=>{const s=Math.min(innerWidth/1920,innerHeight/1080);stage.style.transform=`translate(-50%,-50%) scale(${s})`;};
    fit();addEventListener('resize',fit);
    // A still clock on a panel for hours marks it. Step a few pixels each
    // minute; a step is free, where a running animation made the TV lag.
    let driftX=0,driftY=0;
    const step=()=>{const r=Math.random;driftX=Math.round((r()-.5)*16);driftY=Math.round((r()-.5)*12);drift.style.transform=themeBox.style.transform=`translate(${driftX}px,${driftY}px)`;};

    // ---------------------------------------------------------- fonts
    async function applyFont() {
      const f=FONTS[settings.font]||FONTS['Condensed bold'];
      root.style.setProperty('--clock-font',f[0]);root.style.setProperty('--clock-weight',f[1]);root.style.setProperty('--clock-style',f[2]);
      // The cells are set at once, before the font is asked for: a load
      // that is slow, or never answers, must not leave the clock in cells
      // of another width.
      const fit=()=>{const w=widths(f[2],f[1],f[0]);root.style.setProperty('--digit',w.digit);root.style.setProperty('--colon',w.colon);};
      fit();
      try {await document.fonts.load(`${f[2]} ${f[1]} 100px ${f[0]}`,'0123456789:');} catch {}
      fit();
    }

    // ---------------------------------------------------------- drawing
    function tick(how) {
      const now=new Date(),h=now.getHours();
      const text=(h%12||12)+':'+String(now.getMinutes()).padStart(2,'0');
      if(text!==lastText || how) {clock.set(text,h<12?'AM':'PM',how);lastText=text;}
      sub.textContent=now.toLocaleDateString('en-US',{weekday:'long',month:'long',day:'numeric'});
      drawMusicBar();
    }
    // The next four days, as every screen shows them: a short name, the
    // high, the low, the sky and the chance of rain. A forecast kept from
    // yesterday starts on yesterday, so only the days after today count.
    const dayStamp=d=>d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');
    function nextDays(n=4) {
      const now=new Date(),today=dayStamp(now);
      const days=(data.weather?.days||[]).filter(d=>d && Number.isFinite(d.high) && Number.isFinite(d.low) && (!d.date || d.date>=today));
      return days.slice(1,1+n).map((d,i)=>{
        const [y,m,dd]=String(d.date||'').split('-').map(Number);
        const date=y?new Date(y,m-1,dd):new Date(now.getFullYear(),now.getMonth(),now.getDate()+i+1);
        return {name:date.toLocaleDateString('en-US',{weekday:'short'}),high:Math.round(d.high),low:Math.round(d.low),sky:cap(d.sky||''),rain:Math.round(Number(d.rain)||0)};
      });
    }
    // The next twelve hours, from the one we are in, for a theme's own
    // forecast: {hour: 0 to 23, temp, sky, rain}. The server's hours are
    // read once in a while, so the ones gone by are left out.
    function nextHours() {
      const now=new Date(),from=new Date(now.getFullYear(),now.getMonth(),now.getDate(),now.getHours()).getTime();
      return (data.weather?.hours||[]).map(h=>{
        const m=/^(\d{4})-(\d{2})-(\d{2})T(\d{2})/.exec(String(h?.at||''));
        return m && Number.isFinite(h.temp)?{at:new Date(+m[1],+m[2]-1,+m[3],+m[4]),temp:Math.round(h.temp),sky:cap(h.sky||''),rain:Math.round(Number(h.rain)||0)}:null;
      }).filter(h=>h && h.at.getTime()>=from).slice(0,12).map(h=>({hour:h.at.getHours(),temp:h.temp,sky:h.sky,rain:h.rain}));
    }
    let daysSaid='';
    function drawWeather() {
      const w=data.weather,h=new Date().getHours(),night=h<6||h>=18;
      wxOrb.className='jsb-wx-orb '+(night?'moon':'sun');
      wxWhen.textContent=w?.fresh===false?'Last forecast':night?'Tonight':'Now';
      wxTemp.textContent=w?Math.round(w.temp)+'°':'--°';
      wxLine.replaceChildren();
      if(w) wxLine.append(cap(w.sky),el('span','jsb-muted',Number.isFinite(w.low)?` · low ${Math.round(w.low)}°`:''));
      const days=w?nextDays():[],key=JSON.stringify(days);
      if(key===daysSaid) return;
      daysSaid=key;
      cWeather.classList.toggle('has-days',days.length>=2);
      wxDays.replaceChildren(...(days.length>=2?days:[]).map(d=>el('div','jsb-wx-day',el('span','jsb-wx-name',d.name),skyIcon(skyKind(d.sky)),
        el('span','jsb-wx-high',d.high+'°'),el('span','jsb-wx-low',d.low+'°'))));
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
    // ---------------------------------------------------- the side panel
    // For you: at most three lines, each a title and one sentence under it.
    const FY_KINDS=['notice','reminder','weather','health','watch','task','money','date','idea'];
    let forYouSaid='';
    // What the theme's page says of itself (design/screensavers/frame.js).
    const themeSays=name=>{try {return frame?.contentDocument?.documentElement?.dataset?.[name]||'';} catch {return '';}};
    // The days to come are on the screen already: in our own weather card,
    // or in a theme that shows them. A line about the weather would say
    // them a second time, so it is left out.
    const daysShown=()=>nextDays().length>=2 && (!isTheme(scene) || themeSays('days')==='1');
    // The lines For you has now: at most three, and none about the weather
    // when the coming days are on the screen already.
    const forYouList=()=>{
      const said=daysShown();
      return (data.suggestions||[]).filter(x=>x && typeof x.title==='string' && x.title.trim() && !(said && x.kind==='weather')).slice(0,3);
    };
    // A theme that writes For you itself, flat on its picture (data-for-you
    // ="own", every theme from 2026-10-27: "I don't want any boxes"), gets
    // the lines in its data, and the panel stays away.
    const ownForYou=()=>isTheme(scene) && themeSays('forYou')==='own';
    function drawForYou() {
      const list=ownForYou()?[]:forYouList();
      const key=JSON.stringify(list.map(x=>[x.title,x.body,x.kind]));
      if(key===forYouSaid) return;
      forYouSaid=key;
      fyRows.replaceChildren(...list.map(x=>el('div','jsb-fy-row',el('i','jsb-fy-dot '+(FY_KINDS.includes(x.kind)?x.kind:'idea')),
        el('div','jsb-fy-text',el('span','jsb-fy-title',x.title),...(typeof x.body==='string' && x.body?[el('span','jsb-fy-body',x.body)]:[])))));
    }
    // The panel shows only with something to say, and rises into its place
    // when it joins while the screensaver shows. Over a theme, fewer lines
    // may be all that stands clear of the theme's words (placeSide sets
    // sideRows): the last line is left out first.
    const SIDE_ALL=3;
    const sideLines=()=>[...fyRows.children];
    function fitSide() {
      while(fyRows.children.length>Math.max(1,sideRows)) fyRows.lastChild.remove();
    }
    function drawSide() {
      drawForYou();drawCards();
      const list=fyRows.children.length?[pForYou]:[];
      const had=[...side.children];
      if(!(had.length===list.length && had.every((c,i)=>c===list[i]))) {
        side.replaceChildren(...list);
        if(shown) for(const c of list) if(!had.includes(c) && moves(c))
          c.animate([{opacity:0,transform:'translateY(28px)'},{opacity:1,transform:'none'}],{duration:520,easing:EASE}).finished.catch(()=>{});
      }
      root.classList.toggle('has-side',list.length>0);
      fitSide();
    }
    // ------------------------------------------- where the panels stand
    // A theme lays its own words out, and no two themes do it the same way.
    // So the panels look where a theme's words are (its page is ours, on
    // the same address) and stand clear of them, down the right edge or the
    // left: top, middle or bottom. The top right is first choice. Where no
    // place is clear with three lines of For you, they try two lines, then
    // one. Where nothing is clear at all, they cover the fewest words they
    // can. Once they stand clear they stay, so a headline that grows by a
    // line never makes them hop. They never stand in the middle: that is
    // the picture. Over a scene of our own they are always at the top
    // right. Words a theme draws on a canvas cannot be seen from here.
    const SIDE_W=460,SIDE_PAD=18,SIDE_CLEAR=400,SIDE_X={right:1920-96-SIDE_W,left:96};
    const SIDE_SPOTS=[['right','top'],['right','mid'],['right','bottom'],['left','mid'],['left','bottom'],['left','top']];
    function themeWords() {
      let doc=null,win=null;
      try {doc=frame?.contentDocument;win=frame?.contentWindow;} catch {}
      if(!doc?.body || !win) return null;
      const st=stage.getBoundingClientRect(),fr=frame.getBoundingClientRect(),unit=st.width/1920;
      if(!unit) return null;
      const seen=n=>{
        for(let p=n;p && p.nodeType===1;p=p.parentElement) {const c=win.getComputedStyle(p);if(c.display==='none' || c.visibility==='hidden' || Number(c.opacity)<.05) return false;}
        return true;
      };
      const out=[],range=doc.createRange();
      const add=r=>{
        if(r.width<2 || r.height<2) return;
        const x=(fr.left+r.left-st.left)/unit,y=(fr.top+r.top-st.top)/unit,w=r.width/unit,h=r.height/unit;
        // A wall of type is the picture, not words.
        if(w*h<1920*1080*.4 && x<1920 && y<1080 && x+w>0 && y+h>0) out.push([x,y,w,h]);
      };
      for(const n of doc.body.querySelectorAll('*')) {
        if(n.id==='fr-error') continue;
        if(n.classList.contains('fr-card')) {if(seen(n)) add(n.getBoundingClientRect());continue;}
        const texts=[...n.childNodes].filter(k=>k.nodeType===3 && k.nodeValue.trim());
        if(!texts.length || !seen(n)) continue;
        for(const t of texts) {range.selectNodeContents(t);add(range.getBoundingClientRect());}
      }
      return out;
    }
    function sideHit(x,y,h,words) {
      let hit=0;
      for(const [wx,wy,ww,wh] of words) {
        const ox=Math.min(x+SIDE_W+SIDE_PAD,wx+ww)-Math.max(x-SIDE_PAD,wx),oy=Math.min(y+h+SIDE_PAD,wy+wh)-Math.max(y-SIDE_PAD,wy);
        if(ox>0 && oy>0) hit+=ox*oy;
      }
      return hit;
    }
    let sideSpot='',sideRows=SIDE_ALL,sideMove=0;
    const sideY=(sy,h)=>sy==='top'?72:sy==='bottom'?1080-72-h:Math.round((1080-h)/2);
    // `quiet`: the panels are not on the screen yet, so they are put with no fade.
    function placeSide(quiet=false) {
      let spot=null,rows=sideRows;
      const words=isTheme(scene) && frame && side.children.length?themeWords():null;
      if(words) {
        const lines=sideLines(),n=lines.length,full=side.offsetHeight||0;
        // How tall the panel is with only the first k lines.
        const tall=k=>Math.max(120,full-lines.slice(k).reduce((sum,r)=>sum+r.offsetHeight,0));
        const hit=(sp,k)=>sideHit(SIDE_X[sp[0]],sideY(sp[1],tall(k)),tall(k),words);
        // A theme names the places where its picture is calm (data-for-you
        // on its page): they are tried first, in its order.
        const named=themeSays('forYou').split(/\s+/).map(t=>t.split(',')).filter(t=>SIDE_SPOTS.some(sp=>sp[0]===t[0] && sp[1]===t[1]));
        const spots=[...named,...SIDE_SPOTS.filter(sp=>!named.some(t=>t[0]===sp[0] && t[1]===sp[1]))];
        const now=sideSpot?sideSpot.split(','):spots[0];
        spot=now;
        if(hit(now,n)>SIDE_CLEAR) {
          let found=null,least=Infinity;
          for(let k=n;k>=Math.min(1,n) && !found;k--) for(const sp of spots) if(hit(sp,k)<=SIDE_CLEAR) {found=[sp,k];break;}
          // Nothing is clear: the place and the count of lines that cover
          // the least. A line is given up only for a real gain.
          if(!found) for(let k=n;k>=Math.min(1,n);k--) for(const sp of spots) {const h=hit(sp,k);if(h<least*.6) {least=h;found=[sp,k];}}
          if(found) {spot=found[0];rows=n?found[1]:sideRows;}
        }
        if(spot[0]==='right' && spot[1]==='top') spot=null;
      }
      const key=spot?spot.join(','):'';
      if(key===sideSpot && rows===sideRows) return;
      sideSpot=key;sideRows=rows;
      const mine=++sideMove;
      const put=()=>{
        fitSide();
        side.dataset.at=key||'right,top';
        for(const k of ['left','top','right','bottom']) side.style.removeProperty(k);
        if(!spot) return;
        css(side,{left:SIDE_X[spot[0]]+'px',right:'auto'});
        if(spot[1]==='bottom') css(side,{top:'auto',bottom:'72px'});
        else if(spot[1]==='mid') css(side,{top:sideY('mid',side.offsetHeight||320)+'px'});
      };
      if(quiet || !shown || !moves(side)) return put();
      const out=side.animate([{opacity:1},{opacity:0}],{duration:200,easing:FADE,fill:'forwards'});
      out.finished.then(()=>{
        if(mine===sideMove) put();
        side.animate([{opacity:0},{opacity:1}],{duration:320,easing:EASE}).finished.catch(()=>{});
        out.cancel();
      },()=>{});
    }
    // A theme that has just opened has not drawn its words yet. The panels
    // wait out of sight until it has, so they never stand on a word first
    // and step aside after.
    let sideDue=0,sideLooks=[];
    // A theme goes on drawing after its first words (a story fades in, a
    // font arrives), so the panels look again a little later, twice.
    function lookAgain() {
      sideLooks.forEach(clearTimeout);
      sideLooks=[2500,6000].map(ms=>setTimeout(()=>{if(shown && !side.classList.contains('hold')) {drawSide();placeSide();}},ms));
    }
    function settleSide(wait=1100) {
      clearTimeout(sideDue);
      const themed=isTheme(scene);
      // A scene of ours, and the panels are already at the top right with
      // every line: there is nothing to put right.
      if(!themed && !sideSpot && sideRows===SIDE_ALL) {side.classList.remove('hold');drawSide();return;}
      side.classList.add('hold');
      sideDue=setTimeout(()=>{
        // Out of sight: back to the top right, with every line of For you,
        // for the new picture to be tried with.
        sideRows=SIDE_ALL;forYouSaid='';sideSpot='';side.dataset.at='right,top';
        for(const k of ['left','top','right','bottom']) side.style.removeProperty(k);
        drawSide();
        if(themed) {placeSide(true);lookAgain();}
        side.classList.remove('hold');
      },themed?wait:240);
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
    // The photo scene is never shown any more (Chris, 2026-11-06: "there
    // should be no more backgrounds, it's just themes nowadays"). The drawn
    // scenes always work.
    const available=()=>SCENES.filter(s=>s!=='photos');
    const isTheme=id=>themes.some(t=>t.id===id);
    // Left and right walk the favourite themes first, then the scenes, then
    // the other themes. A deleted theme is left out, though one that is
    // the room's pick still shows (the phone's Themes page, 2026-10-09).
    const listed=list=>Array.isArray(list)?list.filter(id=>typeof id==='string'):[];
    function ring() {
      const p=data.themePrefs||{},gone=new Set(listed(p.deleted)),favs=listed(p.favorites);
      const live=themes.filter(t=>!gone.has(t.id)),fav=new Set(favs.filter(id=>live.some(t=>t.id===id)));
      return [...live.filter(t=>fav.has(t.id)).map(t=>t.id),...available(),...live.filter(t=>!fav.has(t.id)).map(t=>t.id)];
    }

    // ---------------------------------------------------------- themes
    // The room as a theme's cards want it (design/screensavers/frame.js).
    function room() {
      const m=data.music,h=data.headlines.length?data.headlines[story%data.headlines.length]:null,w=data.weather;
      const told=h=>({source:h.source||'',ago:ago(h.at),title:h.title});
      const at=m?.duration_ms?((m.progress_ms||0)+Math.max(0,Date.now()-(m.at||Date.now()/1000)*1000))/m.duration_ms:0;
      return {room:data.room,
        weather:w?{temp:w.temp,high:w.high,low:w.low,sky:cap(w.sky),wind:w.wind,days:nextDays(6),hours:nextHours()}:null,
        music:m?.track?{track:m.track,artist:m.artist||'',art:m.art||'',progress:Math.min(1,at)}:null,
        lights:data.lights.slice(0,3).map(l=>({key:l.key,name:l.name,on:Boolean(l.on),color:l.color,value:lightValue(l)})),
        headline:h?{...told(h),photo:h.photo||''}:null,
        // The story on show and the three after it, for a theme that lists the news.
        headlines:[0,1,2,3].slice(0,data.headlines.length).map(i=>told(data.headlines[(story+i)%data.headlines.length])),
        forYou:forYouList().map(x=>({kind:FY_KINDS.includes(x.kind)?x.kind:'idea',title:x.title,body:typeof x.body==='string'?x.body:''}))};
    }
    // A theme made from a picture takes a layout (where its words stand):
    // the one the phone chose for it, or '' for its own. Only text in the
    // layout's own grammar goes on.
    const LAYOUT=/^(auto(:\d{1,2})?|(glass|poster|serif|fine|block),(rise|fade|wipe|zoom|type)(,(tl|tc|tr|ml|mc|mr|bl|bc|br|off)){5})$/;
    const layoutOf=id=>{const l=data.layouts?.[id];return typeof l==='string' && LAYOUT.test(l)?l:'';};
    // ------------------------------------------------ the strip's picture
    // The room asks (api.edge) for the theme's own picture at each piece of
    // the strip behind the TV, while the screensaver shows it. A theme drawn
    // with Frame.gl sends the colours after each frame (frame.js, `edge`).
    // They go to the room `lag` late: the TV spends that long on a picture
    // before it lights it, and a strip shows its colour at once.
    let edgeAsk=null,edgeLag=400,edgeQueue=[];
    const edgeNow=()=>edgeAsk && shown && !paused && frame && isTheme(scene)?edgeAsk:null;
    function edgeIn(got) {
      if(!edgeNow()) {edgeQueue=[];return;}
      const now=performance.now();
      edgeQueue.push({at:now,got});
      let out=null;
      while(edgeQueue.length && now-edgeQueue[0].at>=edgeLag) out=edgeQueue.shift();
      if(edgeQueue.length>120) edgeQueue.splice(0,edgeQueue.length-120);
      if(out) try {opts.onEdge?.(out.got);} catch {}
    }
    function postTheme() {
      const isle=frame?.dataset.id===ISLAND_THEME && island?{island}:{};
      frame?.contentWindow?.postMessage({room:room(),bare:root.classList.contains('bare'),home:!shown,run:!paused,layout:layoutOf(frame.dataset.id),keys:true,edge:edgeNow(),
        beatMs:WATCH.beatMs,...isle},location.origin);
    }
    const islandRead=islandFeed({read:opts.islandRead,post(m) {island=m;postTheme();}});
    const feedIsland=()=>islandRead.theme(frame && !paused?frame.dataset.id:null);
    // A theme may take the remote (a living city, design/screensavers/city.js).
    // It says {keys:'up'}: Up is mine while my words show. Then {keys:'all'}:
    // every arrow, OK and Back are mine, until it says {keys:''} again. It may
    // also ask for the next story ({story:1}) and for one of the room's lights
    // to be switched ({light:key}), each after a press of the remote.
    const THEME_KEYS=['up','down','left','right','enter','space','back','escape','backspace'];
    let themeKeys='',themeKeysAt=0;
    addEventListener('message',e=>{
      if(!frame || e.source!==frame.contentWindow || !e.data || typeof e.data!=='object') return;
      if(e.data.beat && typeof e.data.beat==='object') {heard(e.data.beat);return;}
      if(e.data.edge && typeof e.data.edge==='object' && !Array.isArray(e.data.edge)) {edgeIn(e.data.edge);return;}
      if(typeof e.data.keys==='string') {themeKeys=shown && ['up','all'].includes(e.data.keys)?e.data.keys:'';themeKeysAt=Date.now();}
      if(e.data.type && typeof e.data.type==='object') {frameType=e.data.type;wear(frameType);}
      if(!shown) return;
      if(e.data.story===1 && data.headlines.length>1) turnStory();
      if(typeof e.data.light==='string') {const l=data.lights.slice(0,3).find(x=>x.key===e.data.light);if(l) opts.onToggleLight?.(l.key);}
    });
    // The key goes to the theme: true when it did. A theme that holds every
    // key and then says nothing for a minute has lost them, so a theme that
    // broke can never keep the TV asleep.
    function themeKey(name) {
      if(!frame || !isTheme(scene) || !THEME_KEYS.includes(name)) return false;
      if(themeKeys==='all' && Date.now()-themeKeysAt>60000) themeKeys='';
      if(themeKeys!=='all' && !(themeKeys==='up' && name==='up' && !root.classList.contains('bare'))) return false;
      themeKeysAt=Date.now();
      frame.contentWindow?.postMessage({key:name},location.origin);
      return true;
    }
    let paused=false,frameType=null;

    // ---------------------------------------------------- the watchdog
    // Chris, 2026-11-03: "sometimes the screen in the background is just
    // black. So we need a way to make sure this doesn't happen". A theme
    // posts a beat every 5 seconds (frame.js, "the heartbeat"). While its
    // picture should move (no app over it, the page not hidden), a theme is
    // at fault when:
    //   silent   no beat for 20 seconds: its page did not load, or stopped
    //   lost     its WebGL picture is lost, two beats in a row
    //   error    the red error box shows, two beats in a row
    //   frozen   its loop drew no frame, two beats in a row
    //   blank    every pixel it read was black, two beats in a row
    //   picture  a big picture of it has not loaded, two beats in a row
    // A fault reloads the theme. A second fault of the same theme within ten
    // minutes puts the flow of light in its place (our own scene: no frame,
    // no WebGL). The theme is tried again after one turn of the scenes (3
    // minutes), then after twice as long each time, up to an hour. A person
    // who picks a scene, and the screensaver coming up again, try it at once.
    // Each fault goes to the page (opts.onThemeFault), which records it.
    // A paused theme or a hidden page is never at fault: WebKit stops the
    // timers of a hidden page, so its silence says nothing.
    const WATCH={beatMs:5000,silentMs:20000,windowMs:10*60000,benchMs:SCENE_MS,...(opts.watch||{})};
    const BENCH_MAX=60*60000,WHY=['lost','error','frozen','blank','picture'];
    let watch=null,watchTick=Date.now(),bench=null;
    const faultTimes=new Map(),faultLog=[];
    const watching=()=>Boolean(frame && watch && !watch.old && !paused && !document.hidden);
    const count=v=>Number.isFinite(v)?Math.max(0,Math.round(v)):0;
    function watchStart(id) {watch={id,at:Date.now(),heard:0,grace:0,beats:0,last:null,bad:{},old:false};}
    // A theme whose frame.js is from before the heartbeat posts none, and is
    // not watched. A page with no frame at all (an error page) stays watched.
    function watchLoaded() {
      if(!watch) return;
      try {const F=frame.contentWindow.Frame;if(F && !F.beats) watch.old=true;} catch {}
    }
    function heard(b) {
      if(!watch) return;
      watch.heard=Date.now();watch.beats++;
      const l=watch.last={frames:count(b.frames),loops:count(b.loops),lost:count(b.lost),losses:count(b.losses),
        blank:typeof b.blank==='boolean'?b.blank:null,pic:count(b.pic),error:typeof b.error==='string'?b.error.slice(0,200):'',run:b.run!==false};
      if(!watching() || !l.run || b.still) {watch.bad={};return;}
      const now={lost:l.lost>0,error:Boolean(l.error),frozen:l.loops>0 && l.frames===0,blank:l.blank===true,picture:l.pic>0};
      for(const k of WHY) watch.bad[k]=now[k]?(watch.bad[k]||0)+1:0;
      const why=WHY.find(k=>watch.bad[k]>=2);
      if(why) fault(why);
    }
    function tickWatch() {
      const now=Date.now(),gap=now-watchTick;watchTick=now;
      if(!watch) return;
      // Paused, hidden, or back from a sleep (a long gap between two ticks):
      // the silent clock starts again, and no bad beat carries over.
      if(!watching() || gap>Math.max(3000,WATCH.beatMs*3)) {watch.grace=now;watch.bad={};return;}
      if(now-Math.max(watch.at,watch.heard,watch.grace)>WATCH.silentMs) fault('silent');
    }
    setInterval(tickWatch,Math.min(5000,WATCH.beatMs));
    document.addEventListener('visibilitychange',()=>{if(watch) {watch.grace=Date.now();watch.bad={};}});
    function fault(why) {
      const id=watch.id,now=Date.now();
      const times=(faultTimes.get(id)||[]).filter(t=>now-t<WATCH.windowMs);times.push(now);faultTimes.set(id,times);
      const did=times.length>=2?'fallback':'reload';
      const info={theme:id,why,did,faults:times.length,under:!shown,beat:watch.last,at:now};
      faultLog.push(info);if(faultLog.length>20) faultLog.shift();
      if(did==='reload') reloadTheme();else benchTheme(id);
      try {opts.onThemeFault?.(info);} catch {}
    }
    // A new frame with the same page, in the old one's place. The panels
    // stay where they stand: the theme's words come back where they were.
    function reloadTheme() {
      const id=frame.dataset.id,old=frame;
      themeKeys='';edgeQueue=[];
      frame=makeFrame(id);old.replaceWith(frame);
      watchStart(id);
    }
    // The flow of light stands in, on the screensaver or under the home
    // screen, wherever the theme was.
    function benchTheme(id) {
      const n=bench?.id===id?bench.n+1:1;
      clearTimeout(bench?.timer);
      bench={id,n,timer:setTimeout(()=>retryTheme(id),Math.min(BENCH_MAX,WATCH.benchMs*2**(n-1)))};
      const resting=!shown;
      setScene('flow');
      if(resting) lie();
    }
    function retryTheme(id) {
      if(bench?.id!==id) return;
      bench.timer=0;
      // Only if nothing has moved on: the flow still stands in for this theme.
      if(scene==='flow' && pinnedScene===id) setScene(id);
    }
    const clearBench=()=>{clearTimeout(bench?.timer);bench=null;};

    // A theme's frame. The layout goes in the address too, so the theme
    // opens in it and its own layout never shows first.
    function makeFrame(id) {
      const f=el('iframe');f.dataset.id=id;f.tabIndex=-1;
      f.setAttribute('aria-hidden','true');f.setAttribute('scrolling','no');
      f.addEventListener('load',()=>{if(f===frame) {postTheme();watchLoaded();}});
      f.src=BASE+id+'.html'+(layoutOf(id)?'?layout='+encodeURIComponent(layoutOf(id)):'');
      return f;
    }
    function openTheme(id) {
      if(frame?.dataset.id===id) return;
      closeTheme();
      themeKeys='';
      edgeQueue=[];
      frame=makeFrame(id);
      // The panels wait for the theme's page, then for its words (and four
      // seconds at most, for a page that never loads).
      settleSide(4000);frame.addEventListener('load',()=>settleSide());
      under.append(frame);under.hidden=false;feedIsland();
      frameType=null;wear(null);
      watchStart(id);
      tellUnder();
    }
    function closeTheme() {
      if(!frame) return;
      themeKeys='';watch=null;
      frame.remove();frame=null;under.hidden=true;island=null;feedIsland();
      frameType=null;wear(null);
      tellUnder();settleSide();
    }
    // What runs under the page: a theme's id, the scene resting there, or
    // nothing.
    const underNow=()=>frame?.dataset.id||(rested || root.classList.contains('low')?scene:null);
    let toldUnder;
    function tellUnder() {
      const now=underNow();
      if(now===toldUnder) return;
      toldUnder=now;
      try {opts.onUnder?.(now);} catch {}
    }
    // ------------------------------------------- resting under the page
    // A scene of our own stays under the home screen after a wake (Chris,
    // 2026-10-09): the screensaver drops behind the page (`low`) and, once
    // the move is over, keeps only its picture (`rested`). It runs while
    // the home screen shows, and stops while an app covers it.
    let rested=false;
    function runScene() {
      const on=shown || (rested && !paused);
      if(scene==='flow' && on) flow.start();else flow.stop();
      if(scene==='smiski' && on) smiski.start();else smiski.stop();
    }
    function lie() {
      rested=true;root.hidden=false;
      root.classList.remove('on','leaving','bare');root.classList.add('low','rested');
      runScene();tellUnder();
    }
    function rise() {
      if(!rested) return;
      rested=false;root.classList.remove('rested');
      if(!shown) {root.hidden=true;root.classList.remove('low');}
      runScene();tellUnder();
    }
    function announce() {
      const t=themes.find(x=>x.id===scene),list=ring();
      label.textContent=(t?t.name:SCENE_NAMES[scene]||cap(scene))+(list.includes(scene)?` · ${list.indexOf(scene)+1} of ${list.length}`:'');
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
      if(themed) {rise();openTheme(scene);} else closeTheme();
      if(shown && quick) announce();
      [...pager.children].forEach((p,i)=>{p.classList.toggle('on',SCENES[i]===scene);p.hidden=!available().includes(SCENES[i]);});
      root.dataset.scene=scene;
      credit.textContent='';
      if(scene==='photos') drawPhoto(true);
      runScene();tellUnder();
    }
    function turn() {
      if(pinnedScene || Date.now()-sceneAt<SCENE_MS) return;
      const list=available();setScene(list[(list.indexOf(scene)+1)%list.length]);
    }

    // ------------------------------------------- coming up and going away
    // Where the big clock sits when it is the home screen's small clock:
    // the move that puts its digits exactly on the home screen's digits.
    // Null when there is no clock to sit on: a theme draws its own clock,
    // and the page may be on another screen or not have said. Null too when
    // the two clocks would not be the same picture (another font, or another
    // count of digits): the big clock then fades in by itself, because a
    // stand-in that does not match is a jump.
    function seat(small) {
      if(!laidOut(small) || root.classList.contains('themed')) return null;
      const s=stage.getBoundingClientRect(),unit=s.width/1920,to=small.getBoundingClientRect(),big=clock.digits.offsetHeight;
      if(!unit || !big || !to.height) return null;
      const k=to.height/unit/big;
      if(Math.abs(clock.digits.offsetWidth*k*unit-to.width)>1) return null;
      if(firstFamily(getComputedStyle(small).fontFamily)!==firstFamily(getComputedStyle(clock.digits).fontFamily)) return null;
      const x=(to.left-s.left)/unit-driftX-top.offsetLeft-clock.digits.offsetLeft*k;
      const y=(to.top-s.top)/unit-driftY-top.offsetTop-clock.digits.offsetTop*k;
      return `translate(${x.toFixed(2)}px,${y.toFixed(2)}px) scale(${k.toFixed(4)})`;
    }
    // The home clock's digits step aside while the big clock stands in for
    // them, and only then. Under the full picture they are back, so nothing
    // on the home screen is ever left switched off.
    let carried=null;
    function carry(n) {
      if(carried && carried!==n) carried.style.visibility='';
      carried=n||null;
      if(n) n.style.visibility='hidden';
    }
    const homeNow=()=>{let h=null;try {h=opts.home?.();} catch {} return h||{};};
    // The home screen's parts beside its clock (AM, the date). They are in
    // the big clock's way, so they fade while it stands there. They never
    // change place, and nothing else on the home screen is touched: its
    // apps hold still and the picture dissolves over them.
    const beside=home=>[...(home.parts||[])].filter(laidOut);
    // A picture that is see-through cannot cover the home screen, so the
    // home screen itself fades then, as one and in its place. Under a solid
    // picture it is left alone: two fades at once would dip to black.
    const seeThrough=()=>/^transparent$|^rgba\(.*,\s*0\)$|\/\s*0\)$/.test(getComputedStyle(veil).backgroundColor);
    const wholeOf=(home,lying)=>(lying || seeThrough()) && laidOut(home.whole)?home.whole:null;
    const GONE={opacity:0};
    let gone=0,cardsDue=0,themeDue=0;
    function putAway() {
      if(shown) return;
      clearTimeout(themeDue);
      // A scene of our own stays as the home screen's picture: only the
      // clock and the cards go (they are hidden before the moves let go).
      if(!isTheme(scene)) {lie();land('own');carry(null);return;}
      root.hidden=true;root.classList.remove('leaving','low');
      land('own');carry(null);
      // A theme is a whole page, and it stays on under the home screen.
      postTheme();
    }
    // Coming up, a little over two seconds. The picture dissolves over the
    // home screen, which holds still, and settles from a touch closer. The
    // clock grows out of the home screen's. Then the cards rise one after
    // another.
    // The page's stage is hidden while the screensaver fully covers it.
    const cover=on=>document.documentElement.classList.toggle('jsb-covered',on);
    function comeUp(fresh) {
      clearTimeout(gone);clearTimeout(cardsDue);clearTimeout(themeDue);
      // A scene resting under the home screen is already up: it stays
      // under the page (`low`) while the home screen fades off it.
      // So is one on its way under it (a wake turned round on its way).
      const lying=rested || root.classList.contains('low');rested=false;root.classList.remove('rested');
      root.hidden=false;void root.offsetWidth;root.classList.add('on');root.classList.remove('bare','leaving');
      if(fresh) step();
      drawSide();
      // A theme under the home screen had its words put away. They are
      // back before the panels rise, and that is when the panels look.
      placeSide(true);
      if(isTheme(scene) && !side.classList.contains('hold')) {sideDue=setTimeout(()=>placeSide(true),1350);lookAgain();}
      const atop=()=>{if(shown) {root.classList.remove('low');tellUnder();}};
      if(!able(root)) {land('own');land('home');carry(null);cover(true);atop();tick('roll');return;}
      // A screen that asks for less motion gets the plain fade.
      if(calm()) {land('home');carry(null);fly('own',lying?stage:root,GONE,true,{duration:300,easing:'linear'}).finished.then(()=>{if(shown) {land('own');cover(true);atop();}},()=>{});tick('roll');return;}
      // The digits are drawn before they are measured. A clock that grows
      // out of the home screen's already says the time; one with no clock
      // to grow out of opens from zero, as it always has.
      tick('snap');
      const home=homeNow(),at=seat(home.clock);
      if(at) carry(home.clock);else if(fresh) tick('roll');
      const mine=hold();
      if(!lying) {
        fly('own',veil,GONE,true,{duration:1400,easing:SWELL});
        fly('own',backdrop,{transform:'scale(1.08)'},true,{duration:2200,easing:SWELL});
      }
      for(const n of nightLayers) fly('own',n,GONE,true,{duration:1400,easing:SWELL});
      if(at) {
        fly('own',top,{transform:at},true,{duration:1500,easing:SWELL});
        for(const n of [clock.ampm,sub]) fly('own',n,GONE,true,{duration:600,delay:900,easing:FADE});
      } else fly('own',top,{opacity:0,transform:'translateY(18px)'},true,{duration:900,delay:400});
      // The glass cards blur what is behind them, so they are not drawn at
      // all until their turn.
      if(fresh) cards.style.visibility='hidden';
      [...cards.children].forEach((c,i)=>fly('own',c,{opacity:0,transform:'translateY(36px)'},true,{duration:800,delay:1300+Math.min(i,4)*120}));
      // The side panels rise after the cards. They have no blur, so they
      // need no hiding before their turn.
      [...side.children].forEach((c,i)=>fly('own',c,{opacity:0,transform:'translateY(36px)'},true,{duration:800,delay:1500+i*160}));
      for(const n of [pager,credit]) fly('own',n,GONE,true,{duration:600,delay:1700,easing:FADE});
      // The home screen's half: only what is in the big clock's way fades,
      // and only when the big clock stands on the home clock.
      const parts=at?beside(home):[],whole=wholeOf(home,lying),named=new Set([...parts,whole]);
      for(const n of [...flights.home.keys()]) if(!named.has(n)) drop('home',n);
      for(const n of parts) fly('home',n,GONE,false,{duration:350,easing:FADE});
      if(whole) fly('home',whole,GONE,false,{duration:900,easing:FADE});
      release(mine,()=>{if(fresh) cardsDue=setTimeout(()=>{cards.style.visibility='';},1280);},
        // Every part has arrived and the picture covers the home screen:
        // all of it is let go at once, and the home screen is hidden (with
        // a theme the veil is see-through, and the home screen's parts
        // would stand back up behind it).
        ()=>{if(shown) {cover(true);land('own');land('home');carry(null);atop();}});
    }
    // Going away, one second. The cards drop, the picture swells past and
    // dissolves off the home screen, which is already in its place, and
    // the clock shrinks onto the home screen's. The home screen takes
    // presses from the first moment.
    function goAway() {
      clearTimeout(gone);clearTimeout(cardsDue);cards.style.visibility='';
      if(!side.classList.contains('hold')) clearTimeout(sideDue);
      sideLooks.forEach(clearTimeout);
      // Whether the picture had covered the home screen, or was fading it:
      // only then does the home screen fade back in over a picture that
      // stays. A wake in the first moment of coming up leaves the home
      // screen as it was, whole, and the picture settles under it.
      const hadCovered=document.documentElement.classList.contains('jsb-covered');
      root.classList.remove('on');cover(false);
      if(!able(root)) {land('home');return putAway();}
      root.classList.add('leaving');
      // A scene of our own stays: it drops behind the page, and the home
      // screen fades in over the same picture.
      const staying=!isTheme(scene);
      if(staying) {root.classList.add('low');tellUnder();}
      if(calm()) {land('home');carry(null);fly('own',staying?stage:root,GONE,false,{duration:180,easing:'linear'});gone=setTimeout(putAway,200);return;}
      const home=homeNow(),at=seat(home.clock);
      carry(at?home.clock:null);
      const mine=hold();
      // Cards already put away with down stay away: no flash back to view.
      [...cards.children].forEach((c,i)=>fly('own',c,{opacity:0,transform:'translateY(24px)'},false,{duration:320,delay:Math.min(i,4)*50,easing:FADE}));
      [...side.children].forEach((c,i)=>fly('own',c,{opacity:0,transform:'translateY(24px)'},false,{duration:320,delay:i*50,easing:FADE}));
      for(const n of [pager,credit]) fly('own',n,GONE,false,{duration:300,easing:FADE});
      if(at) {
        fly('own',top,{transform:at},false,{duration:AWAY_MS,easing:SETTLE});
        for(const n of [clock.ampm,sub]) fly('own',n,GONE,false,{duration:300,easing:FADE});
      } else fly('own',top,{opacity:0,transform:'translateY(-14px)'},false,{duration:400,easing:FADE});
      if(!staying) {
        fly('own',veil,GONE,false,{duration:900,easing:FADE});
        fly('own',backdrop,{transform:'scale(1.08)'},false,{duration:AWAY_MS,easing:SETTLE});
      }
      for(const n of nightLayers) fly('own',n,GONE,false,{duration:900,easing:FADE});
      // The home screen's half. A part it no longer names is let go at
      // once, so a wake can never leave one switched off. The parts beside
      // the clock come back as the big clock lands.
      const parts=at?beside(home):[],whole=wholeOf(home,staying && (hadCovered || flights.home.has(home.whole))),named=new Set([...parts,whole]);
      for(const n of [...flights.home.keys()]) if(!named.has(n)) drop('home',n);
      const back=parts.map(n=>fly('home',n,GONE,true,{duration:450,delay:500,easing:FADE}));
      if(whole) back.push(fly('home',whole,GONE,true,{duration:900,easing:FADE}));
      // The row of apps rises into place as the picture lets go of it,
      // one tile a beat after the last (Chris, 2026-10-26: "beautiful frame
      // motion animations when i hit wake on both the tv and the remote").
      // Only on a wake: coming up, the home screen holds still. Tiles that
      // sank one by one in 0.3 s read as a flicker on the bedroom TV
      // (2026-10-05), so this rise is slow and starts soft, and each tile's
      // wait is inside its own frames.
      const row=(home.rise||[]).filter(laidOut).slice(0,RISE_MAX);
      row.forEach((t,i)=>back.push(fly('home',t,{opacity:0,transform:'translateY(56px)'},true,{duration:RISE_MS,delay:RISE_AT+i*RISE_STEP,easing:SETTLE})));
      release(mine,()=>{gone=setTimeout(putAway,AWAY_MS);});
      // The home screen redraws once, when its last part is back.
      Promise.allSettled(back.map(a=>a.finished)).then(()=>{if(mine===run) land('home');});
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
        while(warm.size>40) warm.delete(warm.keys().next().value);
        drawWeather();drawMusic();drawLights();drawStory();drawSide();
        // A theme's words may have moved (a song started, the phone chose
        // another layout): the panels look again once the theme has drawn.
        if(shown && isTheme(scene) && !side.classList.contains('hold')) {clearTimeout(sideDue);sideDue=setTimeout(()=>placeSide(),1200);}
        if(shown) {tick();if(scene==='photos') drawPhoto();if(!available().includes(scene) && !isTheme(scene)) setScene('flow');}
        postTheme();
      },
      configure(next={}) {
        if(next.font && FONTS[next.font]) settings.font=next.font;
        if(typeof next.night==='boolean') settings.night=next.night;
        root.classList.toggle('night',settings.night);
        save(settings);
        return applyFont().then(()=>{if(shown) tick('roll');return api.settings;});
      },
      // With nothing passed the scenes take turns. `scene` keeps one up: a
      // scene, a theme's id, or one Smiski clip (smiski-day, smiski-night,
      // smiski-dark). `photo` keeps one picture up in the photo scene.
      show(pick={}) {
        clearBench();
        const clip=HELD[pick.scene]||null,want=clip?'smiski':pick.scene;
        // Leaving Smiski stops it first, so letting go of a held clip does
        // not fetch the next one for a scene that is on its way out.
        if(want!=='smiski') smiski.stop();
        smiski.hold(clip);
        pinnedScene=SCENES.includes(want)||isTheme(want)?want:null;
        wanted=!pinnedScene && THEME_ID.test(want||'')?want:null;
        fetchWanted();
        if((pick.photo||null)!==pinnedPhoto) {pinnedPhoto=pick.photo||null;photoAt=-1;}
        const wasShown=shown;shown=true;
        // A wake still on its way is turned round, not started over.
        const fresh=root.hidden;
        setScene(pinnedScene || (wasShown || !fresh?scene:available()[Math.floor(Date.now()/SCENE_MS)%available().length]));
        postTheme();
        if(wasShown) return;
        comeUp(fresh);
        timers=[setInterval(()=>{tick();turn();},1000),
          setInterval(turnStory,STORY_MS),
          setInterval(()=>{if(scene==='photos') drawPhoto();},15000),setInterval(step,DRIFT_MS)];
      },
      hide() {
        if(!shown) return;
        shown=false;themeKeys='';timers.forEach(clearInterval);timers=[];
        // A theme stops its own drawing; a scene of ours goes on under the
        // home screen (putAway), so it is not stopped on the way.
        settling.forEach(a=>a.cancel());settling.clear();
        postTheme();
        goAway();
      },
      // The home screen shows, and this is the phone's pick: a theme runs on
      // under it; anything else means nothing runs under it.
      rest(pick={}) {
        if(shown) return;
        clearBench();
        const clip=HELD[pick.scene]||null,want=clip?'smiski':pick.scene;
        if(isTheme(want)) {pinnedScene=want;setScene(want);return;}
        if(THEME_ID.test(want||'')) {wanted=want;fetchWanted();return;}
        if(!SCENES.includes(want)) {closeTheme();rise();return;}
        // A scene of our own rests under the home screen, as it would after
        // a wake.
        if(want!=='smiski') smiski.stop();
        smiski.hold(clip);
        if((pick.photo||null)!==pinnedPhoto) {pinnedPhoto=pick.photo||null;photoAt=-1;}
        pinnedScene=want;setScene(want);
        if(scene==='photos') drawPhoto(true);
        lie();
      },
      // An app covers the home screen: the theme under it stops drawing.
      pause(on) {
        if(paused===Boolean(on)) return;
        paused=Boolean(on);root.classList.toggle('paused',paused);feedIsland();postTheme();runScene();
      },
      get under() {return underNow();},
      // The strip behind the TV wears the theme's picture: {strips: [{name,
      // points}], lead_s} from the room's layout, or null to stop. Only
      // while the screensaver shows a theme; the colours go to opts.onEdge.
      edge(layout) {
        const strips=(layout?.strips||[]).filter(x=>x && x.live!==false && typeof x.name==='string' && Array.isArray(x.points) && x.points.length)
          .slice(0,4).map(x=>({name:x.name,points:x.points.slice(0,80)}));
        const next=strips.length?strips:null;
        if(JSON.stringify(next)===JSON.stringify(edgeAsk)) return;
        edgeAsk=next;edgeQueue=[];
        edgeLag=Math.round(1000*Math.max(0,Math.min(1.5,-(Number.isFinite(layout?.lead_s)?layout.lead_s:-0.4))));
        postTheme();
      },
      // The type the theme under the page wears, as frame.js said it.
      get type() {return frameType;},
      // Left and right change the scene and keep it; up and down hide or
      // show the cards. Anything else is not ours: the page wakes the TV.
      // A theme that took the remote comes first (themeKey).
      key(name) {
        if(!shown) return false;
        if(themeKey(name)) return true;
        if(name==='left' || name==='right') {
          clearBench();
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
        themeKeys='';
        api.key(dir<0?'left':'right');
        return api.where();
      },
      where() {
        const list=ring(),t=themes.find(x=>x.id===scene);
        return {scene,name:t?t.name:SCENE_NAMES[scene]||cap(scene),n:list.indexOf(scene)+1,of:list.length};
      },
      // What the watchdog knows: the theme it watches, its last beat, how
      // long since a beat came, the theme the flow stands in for, and the
      // last twenty faults.
      health() {
        return {theme:watch?.id||null,watching:watching(),beats:watch?.beats||0,last:watch?.last||null,
          quiet:watch?Date.now()-Math.max(watch.at,watch.heard):null,old:Boolean(watch?.old),
          bench:bench?{theme:bench.id,n:bench.n}:null,faults:faultLog.slice()};
      },
    };
    root.classList.toggle('night',settings.night);
    applyFont();drawWeather();drawSide();setScene('flow');
    return api;
  }

  window.JarvisStandby={mount,islandFeed,digits:drawDigits,wear,awayMs:AWAY_MS,fonts:Object.keys(FONTS),scenes:SCENES,base:BASE};
})();
