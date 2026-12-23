'use strict';
const $=id=>document.getElementById(id);
const esc=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
let data, example=false, page='floor', selected='', offset=0, busy=false, refreshToken=0, lastList='', toastTimer, lastCal='';
const names={C5:'ESP32-C5',C6:'ESP32-C6',S3:'S3 ePaper',WROOM:'ESP32-WROOM',Linux:'Linux'};
const fmt=t=>new Date(t*1000).toLocaleTimeString('en-GB');
function toast(s){$('toast').hidden=false;$('toast').textContent=s;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').hidden=true,2900)}
async function api(path,body){
 const res=await fetch('/api/'+path,body?{method:'POST',headers:{'Content-Type':'application/json','X-RFuck':'1'},body:JSON.stringify(body)}:{cache:'no-store'});
 const out=await res.json();
 if(res.status===401 && path!=='login')return showLogin().then(()=>{throw Error('Sign in again')});
 if(!res.ok)throw Error(out.error||'Request failed');
 return out;
}
async function showLogin(){
 $('app').hidden=true;$('gate').hidden=false;$('modal').close();
 const setup=(await api('setup')).setup;
 $('first').hidden=!setup;
 $('lead').textContent=setup?'Activate this hub using the code printed by the installer.':'Local network monitor';
 $('login').elements.code.required=setup;$('login').elements.new.required=setup;
}
$('login').onsubmit=async e=>{
 e.preventDefault();$('bad').textContent='';
 try{await api('login',Object.fromEntries(new FormData(e.target)));e.target.reset();await launch()}
 catch(err){$('bad').textContent=err.message}
};
$('logout').onclick=async()=>{try{await api('logout',{})}finally{location.reload()}};
function demo(){
 const t=Math.floor(Date.now()/1000)-offset;
 const rooms=[['Living room',0,0,6,4],['Kitchen',6,0,4,4],['Hall',10,0,2,8],['Study',0,4,4.5,4],['Workshop',4.5,4,5.5,4]];
 const nodes=[['Window','C5',.09,.135,-48],['Kitchen','C6',.731,.164,-55],['Omabook','Linux',.12,.825,-62],['E-paper','S3',.714,.83,-51]].map(([name,kind,x,y,v],i)=>{
 const series=Array.from({length:61},(_,s)=>{const a=t+s-60;return Math.round(v+Math.sin(a*.41+i)*3+Math.sin(a*7.7+i)*1.7+(i===0?8:3)*Math.sin(a/5)*Math.cos(a*1.6))});
 return {name,kind,x,y,id:'sample'+i,rssi:series.at(-1),series,online:true,channel:i===2?0:6,csi:-1,limit:-1}});
 return {at:t,nodes,model:'Pi 5 example',plan:{w:12,h:8,rooms:rooms.map(([name,x,y,w,h],i)=>({name,x,y,w,h,id:String(i)}))},status:'Possible activity',zone:'0',profiles:[],devices:[],remaining:0}
}
function number(i){return String(i+1).padStart(2,'0')}
function graph(){
 const n=data.nodes.find(n=>n.id===selected),el=$('graph'),w=el.clientWidth,h=el.clientHeight;
 if(!w)return;
 el.setAttribute('viewBox','0 0 '+w+' '+h);
 $('titleGraph').textContent=n?n.name+' · Signal (dBm)':'Wi-Fi signal';
 $('stats').textContent=n?[names[n.kind],n.channel?'CH '+n.channel:'',n.csi>=0?'CSI change '+(n.csi/100).toFixed(1)+'%':n.rssi===null?'No current reading':'RSSI only',n.limit>0?'TX ceiling '+n.limit/4+' dBm':''].filter(Boolean).join('   /   '):'Last 60 seconds';
 $('details').hidden=!n||example||offset>0;$('csv').disabled=!n||!n.series.some(Number.isFinite);
 let html='',p='',pen=false;
 const signals=n?n.series.filter(Number.isFinite):[];
 const top=Math.max(-30,Math.ceil(Math.max(-120,...signals)/10)*10);
 const bottom=Math.min(-90,Math.floor(Math.min(0,...signals)/10)*10);
 for(let val=top;val>=bottom;val-=Math.ceil((top-bottom)/30)*10){
  let y=14+(top-val)/(top-bottom)*(h-49);
  html+='<text x="12" y="'+(y+4)+'">'+val+'</text><path d="M47 '+y+' H'+(w-18)+'" stroke="#31373b"/>';
 }
 for(let s=0;s<=60;s+=w<490?30:15){
 const x=48+(w-68)*s/60;
 html+='<text x="'+x+'" y="'+(h-10)+'" text-anchor="'+(s===0?'start':s===60?'end':'middle')+'">'+(s===60?'0 s':(s-60)+' s')+'</text>'}
 if(n)n.series.forEach((v,i)=>{if(v===null){pen=false;return}const x=48+(w-68)*i/60,y=14+(top-v)/(top-bottom)*(h-49);
 p+=(pen?' L':' M')+x+' '+y;pen=true;html+='<circle cx="'+x+'" cy="'+y+'" r="1.7" fill="#c0f56c"><title>'+v+' dBm</title></circle>'});
 el.innerHTML=html+(p?'<path d="'+p+'" stroke="#baf367" stroke-linejoin="round" fill="none" stroke-width="2"/>':'<text x="'+w/2+'" y="'+h/2+'" text-anchor="middle">No signal samples</text>');
}
function map(){
 const el=$('map'),w=el.clientWidth,h=el.clientHeight;if(!w)return;
 el.setAttribute('viewBox','0 0 '+w+' '+h);
 const plan=data.plan,s=Math.min((w-72)/plan.w,(h-70)/plan.h),W=plan.w*s,H=plan.h*s,X=(w-W)/2,Y=(h-H)/2;
 let labels="",html='<defs><pattern id="grid" width="'+s+'" height="'+s+'" patternUnits="userSpaceOnUse" x="'+X+'" y="'+Y+'"><path stroke="#354044" fill="none" stroke-width="1" d="M'+s+' 0H0V'+s+'"/></pattern></defs>';
 html+='<rect x="'+X+'" y="'+Y+'" width="'+W+'" height="'+H+'" fill="#192023"/><rect x="'+X+'" y="'+Y+'" width="'+W+'" height="'+H+'" fill="url(#grid)" stroke="#889699" stroke-width="2"/>';
 for(const r of plan.rooms){
 const x=X+s*r.x,y=Y+s*r.y,rw=s*r.w,rh=s*r.h,hot=r.id===data.zone;
 let label=r.name;if(label.length*7+6>rw)label=rw<33?'':label.slice(0,Math.max(1,Math.floor(rw/7)-2))+'…';
 html+='<rect x="'+x+'" y="'+y+'" width="'+rw+'" height="'+rh+'" stroke="#92a2a3" stroke-width="1.7" fill="'+(hot?'#b9f568':'#6e8688')+'" fill-opacity="'+(hot?'.105':'.035')+'"><title>'+esc(r.name)+'</title></rect>';
 const margin=Math.min(13,rh/3);
 const anchor=[.5,.75,.25,.88,.12].map(k=>y+Math.max(margin,Math.min(rh-margin,rh*k))).find(cy=>!data.nodes.some(n=>!n.unplaced&&Math.abs(X+n.x*W-x-rw/2)<label.length*3.6+20 && Math.abs(Y+n.y*H-cy)<29));
 if(rh>32&&anchor)labels+='<text class="room" text-anchor="middle" x="'+(x+rw/2)+'" y="'+(anchor+4)+'">'+esc(label)+'</text>';
 }
 for(let i=0;i<=plan.w;i+=Math.max(1,Math.ceil(49/s))){
 let x=X+i*s;html+='<text text-anchor="middle" x="'+x+'" y="'+(Y-10)+'">'+i+'m</text>'}
 for(let i=0;i<=plan.h;i+=Math.max(1,Math.ceil(46/s))){
 let y=Y+i*s;html+='<text text-anchor="end" x="'+(X-6)+'" y="'+(y+4)+'">'+i+'</text>'}
 if(!plan.rooms.length&&!data.nodes.length)html+='<text class="room" x="'+w/2+'" y="'+h/2+'" text-anchor="middle">Edit floor to place rooms</text>';
 data.nodes.forEach((n,i)=>{
  if(n.unplaced)return;
 const x=X+n.x*W,y=Y+n.y*H,values=n.series.slice(-9).filter(Number.isFinite);
 let a='<g transform="translate('+x+','+y+')"><title>'+esc(n.name)+'</title>';
 if($('rings').getAttribute('aria-pressed')==='true'&&n.online&&values.length>2){
 const r=Math.min(w<500?29:60,20+Math.min(40,(Math.max(...values)-Math.min(...values))*2));
 a+='<circle r="'+r+'" fill="#b9f568" fill-opacity=".06" stroke="#b9f568" stroke-opacity=".5" stroke-dasharray="3 5"/><circle r="'+r*.72+'" fill="#b9f568" fill-opacity=".05" stroke="#b9f568" stroke-opacity=".2"/>'}
 if(n.id===selected)a+='<circle r="19" fill="none" stroke="#e1e9e9"/>';
 a+='<circle r="14" fill="'+(n.online?'#c0f56c':'#8c989e')+'"/><text y="4.3" text-anchor="middle" style="fill:#14181a;font-weight:bold">'+number(i)+'</text></g>';html+=a
 });
 el.innerHTML=html+labels;
}
function draw(){
 if(!data)return;
 const list=data.nodes,plan=data.plan;
 if(!list.some(n=>n.id===selected))selected=list[0]?.id||'';
 $('host').textContent=data.model;
 $('mode').textContent=example?'Simulated data':offset?'History · '+fmt(data.at):'Local hub · live';
 $('mode').className='eyebrow'+(example?' example':'');
 $('demoBanner').hidden=!example;
 $('sample').textContent=example?'Return to live':'View example';
 $('add').hidden=example||offset>0;
 $('edit').hidden=example||offset>0;
 $('goCal').hidden=example||offset>0;
 $('ago').textContent=offset?'−'+offset+'s':'Live';$('live').disabled=!offset;
 $('clock').textContent=fmt(data.at);$('extent').textContent=plan.w+' × '+plan.h+' m';
 $('count').textContent=list.filter(n=>n.online).length+' / '+list.length+' online';
 const id=JSON.stringify(list.map(n=>[n.name,n.kind,n.id,n.unplaced]))+selected+offset;
 if(id!==lastList){
  $('roster').innerHTML=list.length?list.map((n,i)=>'<button data-pick="'+n.id+'" class="device '+(n.id===selected?'chosen':'')+'"><span class="num">'+number(i)+'</span><span>'+esc(n.name)+'<small>'+names[n.kind]+(n.unplaced?' · unplaced':'')+'</small></span><span class="db"></span></button>').join(''):'<div class="empty"><h2>No paired nodes</h2><p>Add your ESP32 or Linux laptop to start collecting link readings.</p></div>';
  lastList=id;
 }
 [...$('roster').querySelectorAll('button')].forEach((b,i)=>{
  const n=list[i];b.querySelector('.num').classList.toggle('connected',n.online);
  b.querySelector('.db').textContent=n.online?(n.rssi===null?'No Wi-Fi':n.rssi+' dBm'):n.age==null?'Waiting':'Offline'
 });
 $('activity').textContent=plan.rooms.find(r=>r.id===data.zone)?.name||data.status;
 $('qualifier').textContent=data.zone!==null?'Possible activity based on link changes.':'Rings show recent signal variation at fixed nodes. They do not measure range.';
 if(page==='floor'){map();graph()}
 if(page==='cal')drawCal();
}
function drawCal(){
 const rows=[{id:'idle',name:'Quiet baseline'},...data.plan.rooms],key=JSON.stringify([rows,data.profiles,!!data.remaining]);
 if(lastCal!==key){
 $('recordings').innerHTML=rows.map(r=>'<div class="record"><span>'+esc(r.name)+'</span><span class="recstate">'+(data.profiles.includes(r.id)?'Recorded':'No sample')+'</span><button data-rec="'+r.id+'" '+(data.remaining?'disabled':'')+'>Record</button></div>').join('');lastCal=key}
 $('capture').textContent=data.remaining?data.notice+' · '+data.remaining+' s':data.notice||'';
}
async function refresh(){
 if($('app').hidden)return;
 const rev=++refreshToken;
 try{
 const out=example?demo():await api('state?ago='+offset);
 if(rev!==refreshToken)return;
 data=out;$('warning').hidden=true;draw();
 }catch(e){$('warning').hidden=false;$('warning').textContent='Data unavailable. Last readings may be stale. '+e.message}
}
async function launch(){
 $('app').hidden=false;$('gate').hidden=true;await refresh()
}
function go(next){
 const exit=example&&next!=='floor';
 if(exit){example=false;offset=0;$('scrub').value=0}
 page=next;
 for(const p of ['floor','cal','devices'])$(p).hidden=p!==page;
 document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('selected',b.dataset.page===page));
 $('pageTitle').textContent={floor:'Ground floor',devices:'Inventory',cal:'Calibration'}[page];
 $('sample').hidden=page!=='floor';
 if(next!=='floor'){offset=0;$('scrub').value=0}
 if(exit){refresh().then(()=>{if(page==='devices')$('inventory').elements.items.value=data.devices.join('\n')});return}
 if(page==='devices')$('inventory').elements.items.value=data.devices.join('\n');
 draw();refresh();
}
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>go(b.dataset.page));
$('goCal').onclick=()=>go('cal');
$('sample').onclick=()=>{example=!example;offset=0;$('scrub').value=0;refresh()};
$('roster').onclick=e=>{const b=e.target.closest('[data-pick]');if(b){selected=b.dataset.pick;draw();$('roster').querySelector('.chosen')?.focus({preventScroll:true})}};
$('rings').onclick=e=>{e.target.setAttribute('aria-pressed',String(e.target.getAttribute('aria-pressed')!=='true'));map()};
$('scrub').oninput=e=>{offset=-Number(e.target.value);refresh()};
$('live').onclick=()=>{offset=0;$('scrub').value=0;refresh()};
$('inventory').onsubmit=async e=>{e.preventDefault();try{await api('devices',{items:e.target.elements.items.value.split('\n').map(x=>x.trim()).filter(Boolean)});toast('Inventory saved');refresh()}catch(e){toast(e.message)}};
$('recordings').onclick=async e=>{if(e.target.dataset.rec)try{await api('calibrate',{id:e.target.dataset.rec});refresh()}catch(e){toast(e.message)}};
$('csv').onclick=()=>{
 const n=data.nodes.find(n=>n.id===selected);if(!n)return;
 const csv='unix_time,node_id,rssi_dbm,source\n'+n.series.map((v,i)=>[data.at-60+i,n.id,v,example?'simulation':'station'].join(',')).join('\n');
 download('rfuck-'+n.id+'.csv',csv);
};
function download(name,text){const link=document.createElement('a');link.download=name;link.href=URL.createObjectURL(new Blob([text],{type:'text/plain'}));link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000)}
function modal(title,html,fn){
 $('modalTitle').textContent=title;$('error').textContent='';$('body').innerHTML='<form id="action">'+html+'</form>';
 if(!$('modal').open)$('modal').showModal();
 $('action').onsubmit=async e=>{e.preventDefault();if(busy)return;busy=true;try{await fn(Object.fromEntries(new FormData(e.target)));await refresh()}catch(e){$('error').textContent=e.message}finally{busy=false}};
}
$('close').onclick=()=>$('modal').close();
const input=(title,name,value,type='text')=>'<label>'+title+'<input required name="'+name+'" type="'+type+'" '+(type==='number'?'min="0" step="0.01"':'maxlength="32"')+' value="'+esc(value)+'"></label>';
function editNode(n){
 const plan=data.plan;
 modal(n?'Node settings':'Add node',
 (n?'':'<label>Hardware<select name="kind">'+Object.entries(names).map(([v,t])=>'<option value="'+v+'">'+t+'</option>').join('')+'</select></label>'+input('Hub LAN IPv4','ip',location.hostname))+
 input('Node name','name',n?.name||'')+
 '<div class="parts">'+input('X from left (m)','x',+(plan.w*(n?.x??.5)).toFixed(2),'number')+input('Y from top (m)','y',+(plan.h*(n?.y??.5)).toFixed(2),'number')+'</div><p>Manual position on the '+plan.w+' × '+plan.h+' m plan. Changes reset calibration.</p><div class="bar"><button class="primary">'+(n?'Save changes':'Create pairing key')+'</button>'+(n?'<button class="danger" type="button" id="remove">Remove</button>':'')+'</div>',
 async d=>{
 if(!n&&(!/^((10|127)\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(d.ip)||d.ip.split('.').length!==4||!d.ip.split('.').every(x=>/^\d{1,3}$/.test(x)&&+x<=255)))throw Error('Enter the Pi’s LAN IPv4 address');
 const result=await api(n?'place':'add',{...d,id:n?.id,x:+d.x/plan.w,y:+d.y/plan.h});
 if(n){$('modal').close();return}
 selected=result.id;
 const linux=d.kind==='Linux';
 const config=linux?[d.ip,result.id,result.key].join('/'):'#pragma once\nconst char WIFI_NAME[] = "";\nconst char WIFI_PASSWORD[] = "";\nconst char HUB_IP[] = "'+d.ip+'";\nconst char NODE_ID[] = "'+result.id+'";\nconst char NODE_KEY[] = "'+result.key+'";\n#define PAPER_ROTATION 0\n';
 modal('Pair '+d.name,'<p>'+(linux?'Paste this string into the Linux installer on the node.':'Save this file in the matching sketch folder, replacing settings.h. Fill in the Wi-Fi fields locally before uploading.')+' This key is shown once.</p><label>Private pairing data<textarea readonly rows="'+(linux?4:9)+'" id="code">'+esc(config)+'</textarea></label><div class="bar"><button class="primary" type="button" id="copy">Copy</button>'+(linux?'':'<button type="button" id="saveH">Save settings.h</button>')+'<button>Done</button></div>',()=>{$('modal').close()});
 if(!linux)$('saveH').onclick=()=>download('settings.h',config);
 $('copy').onclick=async()=>{try{await navigator.clipboard.writeText(config);$('copy').textContent='Copied'}catch{$('code').select();$('error').textContent='Copy the selected text manually.'}};
 });
 if(n)$('remove').onclick=async()=>{if(confirm('Revoke this node key and erase its history?'))try{await api('remove',{id:n.id});$('modal').close();refresh()}catch(e){$('error').textContent=e.message}};
}
$('modal').addEventListener('close',()=>{$('body').replaceChildren()});
$('add').onclick=()=>editNode();
$('details').onclick=()=>editNode(data.nodes.find(n=>n.id===selected));
$('edit').onclick=()=>{
 const p=data.plan;
 modal('Edit floor','<div class="parts">'+input('Width (m)','w',p.w,'number')+input('Depth (m)','h',p.h,'number')+'</div><p>One room per line. Use metres from the top left. Enter name, x, y, width, depth.</p><label>Rooms<textarea rows="7" name="rooms" placeholder="Study, 0, 0, 5, 4">'+esc(p.rooms.map(r=>[r.name,r.x,r.y,r.w,r.h].join(', ')).join('\n'))+'</textarea></label><p>Node positions scale with the floor. Saving clears existing calibration.</p><div class="bar"><button type="button" id="layout">Load example</button><button class="primary">Save floor</button></div>',async d=>{
 const rooms=d.rooms.split('\n').filter(l=>l.trim()).map(line=>{const a=line.split(',').map(s=>s.trim());if(a.length!==5||a.includes(''))throw Error('Enter five values per room');return {name:a[0],x:+a[1],y:+a[2],w:+a[3],h:+a[4]}});
 await api('plan',{w:+d.w,h:+d.h,rooms});$('modal').close()});
 $('layout').onclick=()=>{const f=$('action').elements;f.w.value=12;f.h.value=8;f.rooms.value=demo().plan.rooms.map(r=>[r.name,r.x,r.y,r.w,r.h].join(', ')).join('\n')};
};
window.addEventListener('resize',()=>{if(data&&page==='floor'){map();graph()}});
(async()=>{
 try{const check=await fetch('/api/state');if(check.ok)await launch();else await showLogin()}
 catch(e){$('gate').hidden=false;$('bad').textContent=e.message}
 setInterval(()=>{if(!document.hidden&&!$('app').hidden)refresh()},1200)
})();
