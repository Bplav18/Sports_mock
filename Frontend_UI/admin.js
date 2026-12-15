const API = ["localhost", "127.0.0.1"].includes(location.hostname)
    ? "http://127.0.0.1:8001"
    : "/api";

const $=id=>document.getElementById(id);
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let teams=[],players=[],results=[],sel=null,outcome="sold",team=null,price=0,connected=false;
try{$("key").value=localStorage.getItem("aiq_admin_key")||""}catch(e){}
$("key").addEventListener("input",e=>{try{localStorage.setItem("aiq_admin_key",e.target.value)}catch(x){}});

function toast(t){const e=$("toast");e.textContent=t;e.classList.add("show");setTimeout(()=>e.classList.remove("show"),2200)}
async function api(path,body){
 const o={};
 if(body!==undefined){o.method="POST";o.headers={"Content-Type":"application/json"};o.body=JSON.stringify(body)}
 else if(path==="/undo-last"){o.method="POST";o.headers={}}
 const k=$("key").value.trim();
 if(k){o.headers=o.headers||{};o.headers["x-admin-key"]=k}
 const r=await fetch(API+path,o);
 const j=await r.json().catch(()=>({}));
 if(!r.ok)throw new Error(typeof j.detail==="string"?j.detail:"HTTP "+r.status);
 return j;
}
async function load(){
 try{
  const [s,r]=await Promise.all([api("/state"),api("/results")]);
  teams=s.teams;players=s.remaining_players;results=r.results;connected=true;
  $("status").textContent="Connected · "+players.length+" players left";$("status").className="stat";
  if(sel&&!players.find(p=>p.player_id===sel.player_id))sel=null;
 }catch(e){connected=false;$("status").textContent="Can’t reach the API at "+API;$("status").className="stat bad"}
 draw();
}
const byId=id=>teams.find(t=>t.team_id===id);
function nextLot(){return players.length?players.slice().sort((a,b)=>a.set_order-b.set_order)[0]:null}
function pick(id){sel=players.find(p=>p.player_id===id)||null;team=null;outcome="sold";price=sel?sel.base_price_lakhs/100:0;draw()}
function draw(){drawList();drawForm();drawTeams();drawLog()}
function drawList(){
 const q=$("search").value.toLowerCase();
 const l=players.filter(p=>p.player_name.toLowerCase().includes(q)).slice(0,8);
 $("plist").innerHTML=l.length?l.map(p=>`<div class="pl ${sel&&sel.player_id===p.player_id?"sel":""}" onclick="pick('${p.player_id}')"><span><b>${esc(p.player_name)}</b> <small>${esc(p.role)}${p.is_overseas?", overseas":""}</small></span><small>Set ${p.set_order} · base ₹${p.base_price_lakhs/100} Cr</small></div>`).join(""):`<div class="stat" style="padding:10px 4px">${connected?"No players match.":"Start the API to load players."}</div>`;
}
function warnings(){
 if(!sel||outcome!=="sold"||!team)return "";
 const t=byId(team),w=[];
 if(price<sel.base_price_lakhs/100)w.push("Below the ₹"+sel.base_price_lakhs/100+" Cr base price.");
 if(t.purse_remaining_cr<price)w.push(team+" only has ₹"+t.purse_remaining_cr+" Cr left.");
 if(sel.is_overseas&&t.overseas_slots_left<=0)w.push(team+" has no overseas slot left.");
 return w.join(" ");
}
function drawForm(){
 if(!sel){$("form").innerHTML=`<h2>2. Record the result</h2><div class="stat">Pick a lot above, or press “Next in set order”.</div>`;return}
 const sold=outcome==="sold",ok=!sold||(team&&price>0);
 $("form").innerHTML=`<h2>2. ${esc(sel.player_name)}</h2>
 <div class="stat">${esc(sel.role)}${sel.is_overseas?", overseas":", Indian"} · Set ${sel.set_order} (${esc(sel.set_code)}) · base ₹${sel.base_price_lakhs/100} Cr</div>
 <div class="seg" style="margin-top:12px"><button class="y ${sold?"on":""}" onclick="outcome='sold';draw()">Sold</button><button class="n ${!sold?"on":""}" onclick="outcome='unsold';draw()">Unsold</button></div>
 ${sold?`<div class="lbl"><span>Winning team</span></div>
 <div class="tg">${teams.map(t=>`<button class="tb ${team===t.team_id?"on":""}" ${t.open_slots<=0?"disabled":""} onclick="team='${t.team_id}';draw()">${t.team_id}<small>₹${t.purse_remaining_cr}</small></button>`).join("")}</div>
 <div class="lbl"><span>Final price (₹ crore)</span></div>
 <div class="row2"><input class="inp" id="price" type="number" step="0.05" min="0" value="${price||""}" style="width:130px"><button class="chip" onclick="price=${sel.base_price_lakhs/100};draw()">Base</button><button class="chip" onclick="price=Math.round((price+0.25)*100)/100;draw()">+0.25</button><button class="chip" onclick="price=Math.round((price+1)*100)/100;draw()">+1</button></div>`:""}
 <div class="warn">${warnings()}</div>
 <button class="big" ${ok?"":"disabled"} onclick="submit()">${sold?"Record sale":"Record unsold"}</button>`;
 const pe=$("price");if(pe)pe.oninput=e=>{price=parseFloat(e.target.value)||0;$("form").querySelector(".warn").textContent=warnings();const b=$("form").querySelector(".big");b.disabled=!(team&&price>0)}
}
function drawTeams(){
 $("teams").innerHTML=`<tr><th>Team</th><th>Purse (₹ Cr)</th><th>Slots</th><th>Overseas</th></tr>`+teams.map(t=>`<tr><td><b>${t.team_id}</b></td><td>${t.purse_remaining_cr}</td><td>${t.open_slots}</td><td>${t.overseas_slots_left}</td></tr>`).join("");
}
function drawLog(){
 $("log").innerHTML=results.length?results.slice(-8).reverse().map(r=>`<div class="pl" style="cursor:default"><span><b>${esc(r.player_name)}</b></span><span>${r.sold?esc(r.winning_team)+" · ₹"+r.price_cr+" Cr":"Unsold"}</span></div>`).join(""):`<div class="stat">Nothing recorded yet.</div>`;
 $("undo").disabled=!results.length;
}
async function submit(){
 const sold=outcome==="sold";
 try{
  await api("/lot-result",{player_id:sel.player_id,sold,winning_team:sold?team:null,price_cr:sold?price:0});
  toast(sold?sel.player_name+" → "+team+" for ₹"+price+" Cr":sel.player_name+" unsold");
  sel=null;team=null;await load();
  const n=nextLot();if(n)pick(n.player_id);
 }catch(e){toast("Couldn’t record: "+e.message)}
}
$("undo").onclick=async()=>{try{const r=await api("/undo-last");toast("Undid "+r.undone.player_id);sel=null;await load()}catch(e){toast("Couldn’t undo: "+e.message)}};
$("search").addEventListener("input",drawList);
$("next").onclick=()=>{const n=nextLot();if(n)pick(n.player_id)};
load();