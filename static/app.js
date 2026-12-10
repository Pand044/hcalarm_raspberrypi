const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
const tok=$('meta[name=csrf-token]').content;
async function api(u,m="GET",b){
  const r=await fetch(u,{method:m,credentials:"same-origin",headers:{"X-CSRFToken":tok,"Content-Type":"application/json"},body:b?JSON.stringify(b):undefined});
  if(r.status===401){location="/login";throw 0}
  const j=await r.json().catch(()=>({}));if(!r.ok)throw j;return j}
const S={disarmed:["Disarmed","unlock","Arm system",""],exit:["Exit delay","clock","Cancel","Leave the room now"],armed:["Armed","lock","Hold to disarm","Press and hold for 1 second"],alarm:["Alarm","alert","Hold to disarm","Press and hold for 1 second"],offline:["Unknown","wifi","Waiting for connection",""]};
const esc=t=>String(t).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let st="offline",seen="",loaded=false,ht;
function badge(e,t,c){e.textContent=t;e.className="badge "+c}
function render(d){
  st=d?d.state:"offline";document.body.dataset.s=st;const x=S[st];
  $("#hl").textContent=x[0];$("#hico").setAttribute("href","#"+x[1]);$("#actt").textContent=x[2];$("#hint").textContent=x[3];
  $("#act").disabled=st==="offline";$("#act").style.opacity=st==="offline"?.6:1;
  $("#hbt").textContent=d?"Online":"Offline";$("#hbd").style.background=d?"var(--ok)":"var(--bad)";
  if(!d){$("#hm").textContent="Last seen "+(seen||"unknown");$(".banner span").textContent=`No heartbeat since ${seen||"you opened this page"}. The alarm may not be working.`;return}
  $("#hm").textContent=st==="exit"?"Armed in 0:"+String(d.exit_left).padStart(2,"0"):st==="alarm"?"Motion detected at "+d.last_motion:"Since "+d.since;
  $("#lm").textContent=d.last_motion||"None";$("#lma").textContent=d.last_motion_ago||"No motion yet";
  $("#dt").textContent=d.detections_today;$("#dts").textContent="Since midnight";
  badge($("#sens"),d.mode==="simulated"?"Simulated":"Active",d.mode==="simulated"?"b-ac":"b-ok");
  d.notify_ok===null?badge($("#tgs"),"No messages yet","b-mut"):d.notify_ok?badge($("#tgs"),"Delivered","b-ok"):badge($("#tgs"),"Failed","b-bad");
  $("#wifi").textContent=d.wifi;$("#cpu").textContent=d.cpu;$("#up").textContent=d.uptime;
  $("#sim").closest(".set").style.display=d.mode==="simulated"?"":"none";
  $("#recent").innerHTML=d.recent.map(row).join("");
  if(!loaded){loaded=true;$("#ex").textContent=d.settings.exit_delay;$("#cd").textContent=d.settings.cooldown;$("#rp").textContent=d.settings.repeat_every;$("#rm").textContent=d.settings.repeat_max}}
async function refresh(){try{const d=await api("/api/status");seen=new Date().toTimeString().slice(0,5);render(d)}catch(e){if(e!==0)render(null)}}
const row=e=>`<div class="ev ${e.k}"><div class="chip"><svg class="i"><use href="#${e.k==="m"?"alert":"lock"}"/></svg></div><div><div class="d">${esc(e.d)}</div><div class="s">${esc(e.s)}</div></div><div class="t">${esc(e.t)}</div></div>`;
async function draw(){
  const r={Today:"today","7 days":"7",All:"all"}[$("#rng .on").textContent],l=await api(`/api/events?range=${r}&type=${$("#typ").value}`);
  if(!l.length){$("#logl").innerHTML='<p class="sub" style="padding:20px 0;text-align:center">No events yet. They will appear here when the alarm is armed or motion is detected.</p>';return}
  let h="",d="";l.forEach(e=>{if(e.day!==d){d=e.day;h+=`<div class="day">${esc(d)}</div>`}h+=row(e)});$("#logl").innerHTML=h}
let tt;function toast(m){const t=$("#toast");t.textContent=m;t.classList.add("on");clearTimeout(tt);tt=setTimeout(()=>t.classList.remove("on"),2200)}
const a=$("#act");
a.addEventListener("pointerdown",()=>{if(st==="armed"||st==="alarm"){a.classList.add("hold");ht=setTimeout(async()=>{a.classList.remove("hold");await api("/api/disarm","POST").catch(()=>{});toast("System disarmed");refresh()},900)}});
["pointerup","pointerleave","pointercancel"].forEach(e=>a.addEventListener(e,()=>{clearTimeout(ht);a.classList.remove("hold")}));
a.addEventListener("click",async()=>{if(st==="disarmed"||st==="exit"){await api(st==="exit"?"/api/disarm":"/api/arm","POST").catch(()=>{});refresh()}});
a.addEventListener("keydown",async e=>{if((st==="armed"||st==="alarm")&&e.key==="Enter"){e.preventDefault();await api("/api/disarm","POST");refresh()}});
function go(n){$$(".screen").forEach(s=>s.classList.toggle("on",s.id===n));$$(".nav [data-go],.bottom [data-go]").forEach(b=>b.classList.toggle("on",b.dataset.go===n));scrollTo(0,0);if(n==="log")draw()}
$$("[data-go]").forEach(b=>b.onclick=()=>go(b.dataset.go));
$("#typ").onchange=draw;
$$("#rng button").forEach(b=>b.onclick=()=>{$$("#rng button").forEach(x=>x.classList.remove("on"));b.classList.add("on");draw()});
$$(".step button").forEach(b=>b.onclick=()=>{const e=$("#"+b.dataset.v);e.textContent=Math.max(0,+e.textContent+ +b.dataset.d)});
$("#tg").onclick=e=>e.target.setAttribute("aria-checked",e.target.getAttribute("aria-checked")!=="true");
$("#save").onclick=()=>api("/api/settings","POST",{exit_delay:+$("#ex").textContent,cooldown:+$("#cd").textContent,repeat_every:+$("#rp").textContent,repeat_max:+$("#rm").textContent}).then(()=>{toast("Settings saved");refresh()}).catch(e=>toast(e.error||"Could not save"));
$("#sim").onclick=()=>api("/api/simulate","POST").then(()=>{toast("Motion simulated");refresh()}).catch(e=>toast(e.error||"Failed"));
$("#tst").onclick=()=>api("/api/test-notify","POST").then(r=>toast(r.ok?"Test notification sent":"Test notification failed")).catch(()=>toast("Failed"));
$$("[data-toast]").forEach(b=>b.onclick=()=>toast(b.dataset.toast));
$("#so1").onclick=$("#so2").onclick=()=>api("/logout","POST").finally(()=>location="/login");
$("#today").textContent=new Date().toLocaleDateString("en-US",{weekday:"long",month:"long",day:"numeric",year:"numeric"});
render(null);refresh();setInterval(refresh,3000);

(()=>{
const all=$("#ld-all"),fr=$("#ld-from"),to=$("#ld-to"),md=$("#md"),inp=$("#md-in"),go=$("#md-go");
const isAll=()=>all.getAttribute("aria-checked")==="true";
const qs=()=>isAll()?"all=1":`from=${fr.value}&to=${to.value}`;
const body=()=>isAll()?{all:true}:{from:fr.value,to:to.value};
const fmt=d=>new Date(d+"T00:00:00").toLocaleDateString("en-US",{month:"short",day:"numeric",year:"numeric"});
const span=()=>fr.value&&to.value?` between ${fmt(fr.value)} and ${fmt(to.value)}`:fr.value?` from ${fmt(fr.value)} onward`:` up to ${fmt(to.value)}`;
const valid=()=>isAll()||((fr.value||to.value)&&(!fr.value||!to.value||fr.value<=to.value));
const chk=()=>{go.disabled=isAll()&&inp.value!=="DELETE"};
const exp=()=>{if(!valid())return toast("Choose a valid date range");location.href="/api/logs/export.csv?"+qs()};
all.onclick=()=>{all.setAttribute("aria-checked",String(!isAll()));fr.disabled=to.disabled=isAll()};
$("#ld-exp").onclick=exp;$("#md-e").onclick=exp;
$("#ld-clr").onclick=async()=>{
  if(!valid())return toast("Choose a valid date range");
  try{
    const c=(await api("/api/logs/count?"+qs())).count;
    if(!c)return toast("No events in that range");
    $("#md-p").textContent=isAll()?`This will permanently delete all ${c} events. This cannot be undone.`:`This will permanently delete ${c} events${span()}. This cannot be undone.`;
    $("#md-c").hidden=!isAll();inp.value="";chk();md.hidden=false;(isAll()?inp:$("#md-x")).focus();
  }catch(e){toast(e.error||"Something went wrong")}};
inp.oninput=chk;
$("#md-x").onclick=()=>{md.hidden=true};
md.onclick=e=>{if(e.target===md)md.hidden=true};
document.addEventListener("keydown",e=>{if(e.key==="Escape")md.hidden=true});
go.onclick=async()=>{
  try{const r=await api("/api/logs/clear","POST",{...body(),confirm:inp.value});
    md.hidden=true;toast(`${r.deleted} events deleted`);refresh();if($("#log").classList.contains("on"))draw();
  }catch(e){toast(e.error||"Could not delete")}};
})();

(()=>{
const K="hc_alerts",sw=$("#al-on"),fx=$("#fx");
let ctx,osc,lfo,vt,active=false,silenced=false,testing=false;
const enabled=()=>{try{return localStorage.getItem(K)==="1"}catch(e){return false}};
const save=v=>{try{localStorage.setItem(K,v?"1":"0")}catch(e){}};
const audio=()=>{ctx=ctx||new(window.AudioContext||window.webkitAudioContext)();if(ctx.state==="suspended")ctx.resume();return ctx};
const buzz=()=>{if(navigator.vibrate)navigator.vibrate([900,150,900,150,900,150,900])};
function siren(){
  const c=audio(),g=c.createGain(),m=c.createGain();
  osc=c.createOscillator();osc.type="sawtooth";osc.frequency.value=900;
  lfo=c.createOscillator();lfo.frequency.value=2;m.gain.value=300;
  lfo.connect(m);m.connect(osc.frequency);g.gain.value=.6;osc.connect(g);g.connect(c.destination);
  osc.start();lfo.start()}
function start(txt){
  if(active)return;active=true;$("#fx-t").textContent=txt;fx.hidden=false;
  try{siren()}catch(e){}buzz();vt=setInterval(buzz,4000)}
function stop(){
  if(!active)return;active=false;fx.hidden=true;clearInterval(vt);
  try{osc.stop();lfo.stop()}catch(e){}if(navigator.vibrate)navigator.vibrate(0)}
sw.setAttribute("aria-checked",String(enabled()));
sw.onclick=()=>{const v=sw.getAttribute("aria-checked")!=="true";sw.setAttribute("aria-checked",String(v));save(v);
  if(v){try{audio()}catch(e){}buzz();toast("Alerts enabled. Keep this page open with the screen on.")}else{stop()}};
$("#al-test").onclick=()=>{try{audio()}catch(e){}testing=true;silenced=false;start("Test alert");setTimeout(()=>{testing=false;stop()},4000)};
$("#fx-stop").onclick=()=>{silenced=true;testing=false;stop()};
document.addEventListener("pointerdown",()=>{if(enabled()){try{audio()}catch(e){}if(navigator.vibrate)navigator.vibrate(1)}},{once:true});
const base=render;
render=d=>{base(d);const al=!!d&&d.state==="alarm";
  if(al&&enabled()){if(!silenced)start("Motion detected at "+d.last_motion)}
  else if(!testing){if(!al)silenced=false;stop()}};
})();

(()=>{
const base=render;
render=d=>{base(d);
  if(d){document.body.classList.toggle("member",d.role==="member");
    $("#whoami").textContent=`Signed in as ${d.user} (${{superadmin:"Superadmin",admin:"Admin",member:"Member"}[d.role]||d.role})`}};
const md=$("#pw-md"),f=["#pw-cur","#pw-new","#pw-new2"].map(s=>$(s));
$("#pw-open").onclick=()=>{f.forEach(i=>i.value="");$("#pw-err").textContent="";md.hidden=false;f[0].focus()};
$("#pw-x").onclick=()=>{md.hidden=true};
$("#pw-go").onclick=async()=>{
  if(f[1].value!==f[2].value){$("#pw-err").textContent="The new passwords do not match.";return}
  try{await api("/api/password","POST",{current:f[0].value,new:f[1].value});md.hidden=true;toast("Password changed")}
  catch(e){$("#pw-err").textContent=e.error||"Could not change the password"}};
})();


(()=>{
const md=$("#um-md"),lst=$("#um-list"),er=$("#um-err");
const RN={superadmin:"Superadmin",admin:"Admin",member:"Member"};
const post=(p,b)=>api(p,"POST",b||{});
const btn=(t,c,f)=>{const b=document.createElement("button");b.className="btn "+c;b.textContent=t;b.onclick=f;return b};
const show=(title,html,bs)=>{$("#um-t").textContent=title;$("#um-b").innerHTML=html;$("#um-a").replaceChildren(...bs);md.hidden=false};
const hide=()=>{md.hidden=true;load()};
const fail=e=>toast((e&&e.error)||"Something went wrong");
async function load(){
  let U;try{U=await api("/api/users")}catch(e){return}
  lst.innerHTML=U.map(u=>`<div class="set"><div>${esc(u.name)}${u.me?" (you)":""}<small>${RN[u.role]||esc(u.role)}${u.active?"":" · Disabled"}${u.must_change?" · Must choose a password":""}</small></div><div class="ub"><span class="badge ${u.telegram?"b-ok":"b-mut"}">${u.telegram?"Telegram linked":"No Telegram"}</span>${u.me?"":`<button class="btn sec" data-u="${u.id}">Manage</button>`}</div></div>`).join("");
  $$("#um-list [data-u]").forEach(b=>b.onclick=()=>manage(U.find(x=>x.id==b.dataset.u)))}
function manage(u){
  const B=[];
  if(u.active){
    B.push(btn("Link Telegram","sec",async()=>{try{const r=await post(`/api/users/${u.id}/link-code`);
      show("Link Telegram for "+u.name,`<p>Ask ${esc(u.name)} to open the HCalarm bot in Telegram, press Start, then send this message. It works once and expires in 10 minutes.</p><p class="secret">/link ${esc(r.code)}</p>`,[btn("Done","",hide)])}catch(e){fail(e)}}));
    if(u.telegram)B.push(btn("Unlink Telegram","sec",async()=>{try{await post(`/api/users/${u.id}/unlink`);toast("Telegram unlinked");hide()}catch(e){fail(e)}}));
    B.push(btn("Reset password","sec",async()=>{if(!confirm(`Reset the password for ${u.name}?`))return;
      try{const r=await post(`/api/users/${u.id}/reset`);
        show("New password for "+u.name,`<p>Give ${esc(u.name)} this temporary password. It is shown only once, and ${esc(u.name)} must choose a new one at the next sign-in.</p><p class="secret">${esc(r.password)}</p>`,[btn("Done","",hide)])}catch(e){fail(e)}}));
    B.push(btn(u.role==="admin"?"Make member":"Make admin","sec",async()=>{try{await post(`/api/users/${u.id}/role`,{role:u.role==="admin"?"member":"admin"});toast("Role changed");hide()}catch(e){fail(e)}}));
  }
  B.push(btn(u.active?"Disable":"Enable","sec",async()=>{
    if(u.active&&!confirm(`Disable ${u.name}? They are signed out and stop receiving alerts.`))return;
    try{await post(`/api/users/${u.id}/active`,{active:!u.active});toast(u.active?"Account disabled":"Account enabled");hide()}catch(e){fail(e)}}));
  B.push(btn("Delete…","dng",()=>{
    show("Delete "+u.name+"?",`<p>This removes the account for good. Past log entries keep the name. Type <b>${esc(u.name)}</b> to confirm.</p><input id="um-del" autocomplete="off" autocapitalize="none">`,
      [btn("Cancel","sec",hide),(()=>{const g=btn("Delete","dng",async()=>{try{await post(`/api/users/${u.id}/delete`,{confirm:$("#um-del").value});toast("Account deleted");hide()}catch(e){fail(e)}});g.disabled=true;return g})()]);
    const g=$("#um-a").lastChild;$("#um-del").oninput=e=>{g.disabled=e.target.value!==u.name}}));
  B.push(btn("Close","",hide));
  show(u.name,`<p class="sub">${RN[u.role]||esc(u.role)}${u.active?"":" · Disabled"} · ${u.telegram?"Telegram linked":"No Telegram linked"}</p>`,B)}
md.onclick=e=>{if(e.target===md)hide()};
$("#um-add").onclick=async()=>{er.textContent="";
  try{const r=await post("/api/users",{name:$("#um-name").value,role:$("#um-role").value});$("#um-name").value="";
    show("Account created",`<p>Give ${esc(r.name)} these sign-in details. The password is shown only once and must be changed at the first sign-in.</p><p class="sub">Username</p><p class="secret">${esc(r.name)}</p><p class="sub">Temporary password</p><p class="secret">${esc(r.password)}</p>`,[btn("Done","",hide)])}
  catch(e){er.textContent=(e&&e.error)||"Could not create the account"}};
$$('[data-go="users"]').forEach(b=>b.addEventListener("click",load));
const base=render;
render=d=>{base(d);if(!d)return;
  document.body.classList.toggle("super",d.role==="superadmin");
  const m=$("#pw-md");
  if(d.must_change){if(m.hidden){["#pw-cur","#pw-new","#pw-new2"].forEach(s=>{$(s).value=""});$("#pw-x").hidden=true;
    $("#pw-err").textContent="An administrator set your password. Choose your own to continue.";m.hidden=false;$("#pw-cur").focus()}}
  else $("#pw-x").hidden=false};
})();
