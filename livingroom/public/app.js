(() => {
  'use strict';
  const $=selector=>document.querySelector(selector);
  const tv=document.body.dataset.view==='tv';
  let connected=false,busy=false,queue=[],polling=false,lastTitle='';
  const feedback=(text,error=false)=> {$('#feedback').textContent=text;$('#feedback').classList.toggle('error',error);};
  function pairingNeeded() {
    connected=false;queue=[];
    if(!tv) {$('#pair-panel').hidden=false;$('#controls').hidden=true;$('#controls').disabled=true;$('#unpair').hidden=true;}
    $('#connection').textContent='Pair your phone with the TV.';
  }
  async function api(path,body) {
    const response=await fetch(path,{method:body===undefined?'GET':'POST',credentials:'same-origin',cache:'no-store',
      headers:body===undefined?{}:{'Content-Type':'application/json','X-Jarvis-Remote':'1'},body:body===undefined?undefined:JSON.stringify(body),signal:AbortSignal.timeout(path.startsWith('/api/lights') || path==='/api/command'?30000:10000)});
    const result=await response.json();
    if(!response.ok) {if(response.status===401 && path!=='/api/pair') pairingNeeded();throw new Error(result.error || 'P3 did not accept that control.');}
    return result;
  }
  async function flush() {
    if(busy || !queue.length || !connected) return;
    busy=true;const actions=queue.splice(0,32);
    try {const result=await api('/api/actions',{actions});if(actions.some(a=>!['move','scroll'].includes(a.type))) feedback(result.message || 'Sent to P3.');}
    catch(error) {queue=[];connected=false;browserReady();feedback(error.message,true);$('#connection').textContent='Disconnected. Reconnect before sending more controls.';}
    finally {busy=false;if(queue.length) setTimeout(flush,0);}
  }
  function send(action) {
    if(!connected) {feedback('Connect to the P3 first.',true);return;}
    const last=queue[queue.length-1];
    if(['move','scroll'].includes(action.type) && last?.type===action.type && Math.abs(last.dx+action.dx)<=2000 && Math.abs(last.dy+action.dy)<=2000) {last.dx+=action.dx;last.dy+=action.dy;}
    else if(queue.length<32) queue.push(action);
    else {feedback('Controls are catching up. Try again in a moment.',true);return;}
    if(!busy) setTimeout(flush,30);
  }
  async function ordered(path,body) {
    if(path==='/api/command' && !connected)return api(path,body);
    while(busy || queue.length) {
      await flush();await new Promise(resolve=>setTimeout(resolve,30));
      if(!connected)throw new Error('Connect to the P3 first.');
    }
    if(!connected)throw new Error('Connect to the P3 first.');
    busy=true;
    try {return await api(path,body);} finally {busy=false;if(queue.length)setTimeout(flush,0);}
  }
  async function status() {
    if(polling) return;polling=true;
    try {
      const state=await api('/api/status');connected=state.connected;
      if(!tv) {$('#pair-panel').hidden=true;$('#controls').hidden=false;$('#controls').disabled=false;$('#unpair').hidden=false;}
      browserReady();
      $('#connection').textContent=state.connected?'Connected · '+(state.title || 'P3 browser'):'P3 is online. Start Jarvis on its Windows desktop.';
      if(state.title!==lastTitle) {lastTitle=state.title;queue=[];}
    } catch(error) {
      if(!$('#pair-panel') || $('#pair-panel').hidden) {connected=false;if(!tv) $('#controls').disabled=true;$('#connection').textContent='P3 unreachable. Check Wi-Fi, then Reconnect.';}
    } finally {polling=false;}
  }
  async function display() {
    try {
      const result=await api('/api/display');$('#tv-code').textContent=result.pin;
      const url=result.urls.find(url=>/192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\./.test(url)) || result.urls[0];
      $('#remote-url').textContent=url;$('#remote-url').href=url;
      await status();
    } catch(error) {$('#connection').textContent=error.message;}
  }
  async function loadCatalog() {
    const {services}=await api('/api/catalog');
    for(const container of document.querySelectorAll('[data-services]')) {
      for(const service of services.filter(s=>s.group===container.dataset.services)) {
        const button=document.createElement('button');button.type='button';button.className='service';button.dataset.service=service.id;
        const name=document.createElement('span');name.className='service-name';name.textContent=service.name;
        const caption=document.createElement('span');caption.className='service-open';caption.textContent='Open '+service.name+' ↗';
        button.append(name,caption);button.addEventListener('click',()=>send({type:'launch',service:service.id}));container.append(button);
      }
    }
  }
  document.querySelectorAll('[data-key]').forEach(button=>button.addEventListener('click',()=>send({type:'key',key:button.dataset.key})));
  document.querySelectorAll('[data-action]').forEach(button=>button.addEventListener('click',()=>send(button.dataset.action==='home'?{type:'home'}:{type:'click',button:button.dataset.action==='right-click'?'right':'left'})));
  $('#command-form').addEventListener('submit',async event=> {
    event.preventDefault();
    const input=$('#command-text');const text=input.value.trim();if(!text) return;
    try {const result=await ordered('/api/command',{text});feedback(result.message);if(input.value.trim()===text)input.value='';await status();if(roomVisible())await loadLights();} catch(error) {feedback(error.message,true);}
  });
  function browserReady() {
    for(const element of document.querySelectorAll('[data-key],[data-action],[data-service],#keyboard-form input,#keyboard-form textarea,#keyboard-form button,#sensitivity'))element.disabled=!connected;
  }
  const roomVisible=()=>!$('[data-panel="livingroom"]').hidden;
  let loadingLights=false,changingLights=false;
  async function loadLights() {
    if(loadingLights || changingLights || !roomVisible())return;loadingLights=true;
    try {
      const result=await api('/api/lights');
      const list=$('#light-list');
      if(list.contains(document.activeElement) && document.activeElement.matches('input'))return;
      list.replaceChildren();
      for(const light of result.lights) {
        const card=document.createElement('article');card.className='light-card';card.dataset.light=light.name;
        const heading=document.createElement('div');heading.className='light-heading';
        const info=document.createElement('div'),name=document.createElement('strong'),state=document.createElement('small');
        name.textContent=light.name;state.textContent=light.reachable===false?'Not answering':light.on?(light.brightness==null?'On':light.brightness+'% · On'):'Off';info.append(name,state);
        const power=document.createElement('button');power.type='button';power.textContent=light.on?'Turn off':'Turn on';power.setAttribute('aria-pressed',String(Boolean(light.on)));power.setAttribute('aria-label',power.textContent+' '+light.name);
        power.addEventListener('click',()=>setLight({name:light.name,on:!light.on}));heading.append(info,power);card.append(heading);
        function control(label,type,value,patch,options={}) {
          const wrap=document.createElement('label');wrap.textContent=label;
          const input=document.createElement('input');input.type=type;Object.assign(input,options);input.value=value;input.setAttribute('aria-label',label+' for '+light.name);
          input.addEventListener('change',()=> {input.blur();setLight({name:light.name,on:true,[patch]:type==='color'?input.value.slice(1):Number(input.value)});});
          wrap.append(input);card.append(wrap);
        }
        const supports=light.supports || [];
        if(supports.some(s=>/brightness/i.test(s)))control('Brightness','range',light.brightness || 60,'brightness',{min:1,max:100,step:1});
        if(supports.some(s=>/color/i.test(s))) {
          control('Colour','color','#'+(light.color || 'ffffff'),'color');
          control('Warm / cool white','range',light.color_temp || 4000,'color_temp',{min:2000,max:9000,step:100});
        }
        list.append(card);
      }
      $('#light-status').textContent=result.lights.length?result.lights.filter(l=>l.on).length+' of '+result.lights.length+' lights on · '+new Date().toLocaleTimeString([], {hour:'numeric',minute:'2-digit'}):'No living-room lights reported.';
    } catch(error) {$('#light-status').textContent=error.message;$('#light-list').replaceChildren();}
    finally {loadingLights=false;}
  }
  async function setLight(patch) {
    if(changingLights)return;changingLights=true;
    for(const item of document.querySelectorAll('.room-panel button,.room-panel input'))item.disabled=true;
    try {const result=await api('/api/lights/set',patch);feedback(result.message);}
    catch(error) {feedback(error.message,true);}
    finally {
      changingLights=false;for(const item of document.querySelectorAll('.room-panel button,.room-panel input'))item.disabled=false;
      await loadLights();
    }
  }
  document.querySelectorAll('[data-mode]').forEach(button=>button.addEventListener('click',()=> {
    document.querySelectorAll('[data-mode]').forEach(item=>item.setAttribute('aria-pressed',String(item===button)));
    document.querySelectorAll('[data-panel]').forEach(panel=>panel.hidden=panel.dataset.panel!==button.dataset.mode);
    if(roomVisible())loadLights();
  }));
  document.querySelectorAll('[data-light-all]').forEach(button=>button.addEventListener('click',()=>setLight({name:'all',on:button.dataset.lightAll==='on'})));
  $('#lights-refresh').addEventListener('click',loadLights);
  setInterval(()=>{if(!document.hidden)loadLights();},30000);
  if(tv) {
    // Keyboard/remote navigation for the launcher; streaming pages own theirs.
    document.addEventListener('keydown',event=> {
      if(!['ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(event.key) || ['INPUT','TEXTAREA'].includes(document.activeElement.tagName)) return;
      const buttons=[...document.querySelectorAll('.service')].filter(button=>button.getClientRects().length);
      if(!buttons.length)return;
      const index=buttons.indexOf(document.activeElement);
      const columns=Math.max(1,Math.round($('.services').getBoundingClientRect().width/buttons[0].getBoundingClientRect().width));
      const step={ArrowUp:-columns,ArrowDown:columns,ArrowLeft:-1,ArrowRight:1}[event.key];
      buttons[index<0?0:Math.max(0,Math.min(buttons.length-1,index+step))].focus();event.preventDefault();
    });
    display();setInterval(display,60000);
  } else {
    $('#pair-form').addEventListener('submit',async event=> {
      event.preventDefault();$('#pair-error').textContent='';
      try {await api('/api/pair',{pin:$('#pair-code').value});$('#pair-code').value='';await status();}
      catch(error) {$('#pair-error').textContent=error.message;}
    });
    $('#reconnect').addEventListener('click',status);
    $('#unpair').addEventListener('click',async()=> {try {await api('/api/unpair',{});pairingNeeded();} catch(error) {feedback(error.message,true);}});
    $('#keyboard-form').addEventListener('submit',async event=> {
      event.preventDefault();const input=$('#keyboard-text'),text=input.value;if(!text)return;
      const button=event.submitter;button.disabled=true;
      const actions=[{type:'text',text}];if($('#keyboard-enter').checked)actions.push({type:'key',key:'enter'});
      try {await ordered('/api/actions',{actions});if(input.value===text)input.value='';feedback('Text sent to TV.');}
      catch(error) {feedback(error.message,true);} finally {button.disabled=false;}
    });
    const pad=$('#touchpad'),pointers=new Map();let start=null,last=null,multiple=false,distance=0;
    function center() {const points=[...pointers.values()];return points.length?{x:points.reduce((n,p)=>n+p.x,0)/points.length,y:points.reduce((n,p)=>n+p.y,0)/points.length}:null;}
    pad.addEventListener('pointerdown',event=> {
      if(!connected)return;event.preventDefault();pad.setPointerCapture(event.pointerId);
      pointers.set(event.pointerId,{x:event.clientX,y:event.clientY});
      if(pointers.size===1) {start=Date.now();distance=0;multiple=false;}
      if(pointers.size>1)multiple=true;last=center();pad.classList.add('moving');
    });
    pad.addEventListener('pointermove',event=> {
      if(!connected || !pointers.has(event.pointerId))return;event.preventDefault();
      pointers.set(event.pointerId,{x:event.clientX,y:event.clientY});const next=center();
      const dx=next.x-last.x,dy=next.y-last.y;distance+=Math.hypot(dx,dy);
      if(pointers.size>1) send({type:'scroll',dx:-dx*2,dy:-dy*2});
      else {const speed=Number($('#sensitivity').value);send({type:'move',dx:dx*speed,dy:dy*speed});}
      last=next;
    });
    function release(event,cancel=false) {
      if(!pointers.has(event.pointerId))return;pointers.delete(event.pointerId);
      if(!pointers.size) {
        if(!cancel && !multiple && distance<8 && Date.now()-start<500)send({type:'click',button:'left'});
        pad.classList.remove('moving');start=null;last=null;
      } else last=center();
    }
    pad.addEventListener('pointerup',event=>release(event));pad.addEventListener('pointercancel',event=>release(event,true));pad.addEventListener('lostpointercapture',event=>release(event,true));
    pad.addEventListener('contextmenu',event=>event.preventDefault());
    document.addEventListener('visibilitychange',()=> {pointers.clear();start=null;last=null;pad.classList.remove('moving');queue=[];if(!document.hidden)status();});
    status();
  }
  loadCatalog().then(browserReady).catch(error=>feedback(error.message,true));
  setInterval(()=> {if(!document.hidden)status();},3000);
})();
