// Where your FastAPI server runs (start it with: uvicorn app:app --reload --port 8001)
const API = ["localhost", "127.0.0.1"].includes(location.hostname)
  ? "http://127.0.0.1:8001"
  : "/api";const FILT={"Batter":"Batter","Bowler":"Bowler","All-Rounder":"Allrounder","Wicketkeeper":"Keeper"};
const DEMO=[
{n:"Cameron Green",r:"All-rounder, Australia",f:"Allrounder",v:18400,o:{KKR:72,MI:11,RCB:8,CSK:4}},
{n:"Rachin Ravindra",r:"Batting all-rounder, New Zealand",f:"Allrounder",v:15200,o:{CSK:64,RR:14,SRH:9,DC:6}},
{n:"Mitchell Starc",r:"Fast bowler, Australia",f:"Bowler",v:21100,o:{DC:58,KKR:20,GT:9,MI:7}},
{n:"Jos Buttler",r:"Wicketkeeper-batter, England",f:"Keeper",v:12800,o:{RR:46,PBKS:24,LSG:15,CSK:8}},
{n:"Rishabh Pant",r:"Wicketkeeper-batter, India",f:"Keeper",v:26900,o:{LSG:41,DC:33,CSK:12,RCB:8}},
{n:"Jasprit Bumrah",r:"Fast bowler, India",f:"Bowler",v:30500,o:{MI:81,GT:7,RCB:5,CSK:3}},
{n:"Travis Head",r:"Opening batter, Australia",f:"Batter",v:17300,o:{SRH:69,RCB:12,PBKS:8,KKR:6}},
{n:"Yuzvendra Chahal",r:"Leg-spinner, India",f:"Bowler",v:9800,o:{PBKS:38,RR:27,CSK:19,MI:9}},
{n:"Shreyas Iyer",r:"Middle-order batter, India",f:"Batter",v:14600,o:{PBKS:44,KKR:28,DC:14,RCB:8}}
];
let P=[];
const CATS=[["All","All"],["Batter","Batters"],["Bowler","Bowlers"],["Allrounder","All-rounders"],["Keeper","Keepers"]];
const COL=["#28cc95","#4a7dff","#e8a33d","#a06bff"];
let S={bal:0,pos:[],user:null,src:"loading",view:"home",cat:"All",q:"",cur:null,t:null,side:"Yes",amt:100,expanded:false};
const $=i=>document.getElementById(i),fmt=n=>Math.round(n).toLocaleString("en-US"),ini=n=>n.split(" ").map(w=>w[0]).join("");
const foot=p=>p.foot||fmt(p.v)+" pts vol";
function toast(t){const e=$("toast");e.textContent=t;e.classList.add("show");setTimeout(()=>e.classList.remove("show"),2000)}
function go(v,i,t,side){S.view=v;if(v==="mkt"){S.expanded=false;S.cur=i;S.t=t||Object.keys(P[i].o)[0];S.side=side||"Yes"}window.scrollTo(0,0);render()}
$("q").addEventListener("input",e=>{S.q=e.target.value;if(S.view!=="home")S.view="home";render()});
function render(){
 $("cash").innerHTML=S.user?`<b>${S.user}</b> · ${fmt(S.bal)} pts <button class="link" style="margin-left:6px" onclick="logout()">Log out</button>`:`<button class="link" onclick="location.href='login.html'">Log in</button>`;$("lp").classList.toggle("on",S.view==="port");
 $("cats").style.display=S.view==="home"?"flex":"none";
 $("cats").innerHTML=CATS.map(([k,l])=>`<button class="${S.cat===k?"on":""}" onclick="S.cat='${k}';render()">${l}</button>`).join("");
 $("main").innerHTML=S.view==="home"?home():S.view==="mkt"?market():port();
 if(S.view==="mkt")sum();
}
function home(){
 if(S.src==="loading")return `<div class="empty">
 Loading auction predictions. Please wait...
 </div>`;
 if(S.src==="error")return `<div class="empty">
 Unable to load predictions. Retrying shortly...
 </div>`;
 const q=S.q.toLowerCase();
 const l=P.map((p,i)=>[p,i]).filter(([p])=>(S.cat==="All"||p.f===S.cat)&&(p.n+p.r+Object.keys(p.o).join(" ")).toLowerCase().includes(q));
 if(!l.length)return `<div class="empty">No markets match “${S.q.replace(/</g,"&lt;")}”. Try a player name or a team code like CSK.</div>`;
 return `<h1>IPL auction markets</h1>${strip()}<div class="grid">${l.map(([p,i])=>{
 const e=Object.entries(p.o);return `<div class="card" onclick="go('mkt',${i})"><div class="head"><div class="av">${ini(p.n)}</div><div class="ttl">Which team will ${p.n} sign with?</div></div>
 ${e.slice(0,2).map(([t,v])=>`<div class="opt"><span class="nm">${t}</span><span class="p">${v}%</span><button class="y" onclick="event.stopPropagation();go('mkt',${i},'${t}','Yes')">Yes ${v}¢</button><button class="n" onclick="event.stopPropagation();go('mkt',${i},'${t}','No')">No ${100-v}¢</button></div>`).join("")}
 <div class="foot"><span>${foot(p)}</span><span>+${e.length-2} more</span></div></div>`}).join("")}</div>
 <p class="note">${S.src==="live"?"Odds come from the AuctionIQ model.":"Demo odds for practice."} Virtual points have no cash value.</p>`;
}
function hist(seed,end){let s=0;for(const c of seed)s=(s*31+c.charCodeAt(0))>>>0;const r=()=>(s=(s*1664525+1013904223)>>>0)/4294967296;
 const a=[];let v=Math.max(3,Math.min(90,end+(r()-.5)*30));for(let i=0;i<40;i++){v+=(end-v)*.09+(r()-.5)*5;a.push(Math.max(1,Math.min(97,v)))}a[39]=end;return a}
function chart(p){
 const e=Object.entries(p.o).slice(0,4),W=640,H=240,L=8,R=40,T=10,B=10,mx=Math.min(100,Math.ceil(Math.max(...e.map(x=>x[1]))/20)*20+20);
 const X=i=>L+i*(W-L-R)/39,Y=v=>T+(H-T-B)*(1-v/mx);let g="";
 for(let k=0;k<=mx;k+=20)g+=`<line x1="${L}" x2="${W-R}" y1="${Y(k)}" y2="${Y(k)}" stroke="currentColor" opacity=".18"/><text x="${W-R+6}" y="${Y(k)+4}" font-size="11" fill="currentColor">${k}%</text>`;
 const lines=e.map(([t,v],j)=>{const h=hist(p.n+t,v);return `<polyline fill="none" stroke="${COL[j]}" stroke-width="2" stroke-linejoin="round" points="${h.map((y,i)=>X(i)+","+Y(y)).join(" ")}"/>`}).join("");
 return `<div class="legend">${e.map(([t,v],j)=>`<span><em style="background:${COL[j]}"></em>${t} <b style="color:var(--ink)">${v}%</b></span>`).join("")}</div><svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Chance of each team signing ${p.n} over time (illustrative)">${g}${lines}</svg>`;
}
function market(){
 const p=P[S.cur],e=Object.entries(p.o);
 return `<button class="back" onclick="go('home')">&larr; All markets</button><div class="detail"><div>
 <div class="dh"><div class="av">${ini(p.n)}</div><div><h1>Which team will ${p.n} sign with?</h1></div></div><p class="sub">${p.r} · ${foot(p)}</p>
 ${chart(p)}<p class="note">Illustrative chart, not recorded probability history.</p>
 <div class="list">${e.slice(0,S.expanded?e.length:4).map(([t,v])=>`<div class="orow ${S.t===t?"sel":""}" onclick="S.t='${t}';render()"><span class="nm">${t}</span><span class="p">${v}%</span><button class="y" onclick="event.stopPropagation();S.t='${t}';S.side='Yes';render()">Yes ${v}¢</button><button class="n" onclick="event.stopPropagation();S.t='${t}';S.side='No';render()">No ${100-v}¢</button></div>`).join("")}</div>
 ${e.length>4?`<button class="btn2"
 style="width:100%;margin-top:12px"
 onclick="S.expanded=!S.expanded;render()">
 ${S.expanded?"Show less":"Show more ("+(e.length-4)+" outcomes)"}
 </button>`:""}</div>
 <aside class="trade"><h3>Buy ${S.side}</h3><div class="sm">${p.n} to ${S.t}</div>
 <div class="seg"><button class="y ${S.side==="Yes"?"on":""}" onclick="S.side='Yes';render()">Yes ${p.o[S.t]}¢</button><button class="n ${S.side==="No"?"on":""}" onclick="S.side='No';render()">No ${100-p.o[S.t]}¢</button></div>
 <div class="lbl"><span>Amount</span><span style="color:var(--mute);font-weight:500">pts</span></div>
 <div class="amt"><input id="amt" type="number" min="1" inputmode="numeric" value="${S.amt||""}" aria-label="Points to spend" oninput="S.amt=parseFloat(this.value)||0;sum()"></div>
 <div class="quick">${[50,100,250].map(v=>`<button onclick="S.amt=${v};$('amt').value=${v};sum()">+${v}</button>`).join("")}<button onclick="S.amt=Math.floor(S.bal);$('amt').value=S.amt;sum()">Max</button></div>
 <div class="sum" id="sum"></div></aside></div>`;
}
function price(){const y=P[S.cur].o[S.t];return(S.side==="Yes"?y:100-y)/100}
function sum(){
 const pr=price(),sh=S.amt>0?S.amt/pr:0,bad=!(S.amt>0)?"Enter an amount above 0.":(S.user&&S.amt>S.bal)?"You only have "+fmt(S.bal)+" pts.":"";
 $("sum").innerHTML=`<div><span>Avg price</span><b>${Math.round(pr*100)}¢</b></div><div><span>Shares</span><b>${sh.toFixed(1)}</b></div><div class="win"><span>To win</span><b>${fmt(sh)} pts</b></div><div class="er">${bad}</div><button class="go" ${bad?"disabled":""} onclick="buy()">${S.user?"Buy "+S.side:"Log in to trade"}</button><div class="fine">Each share pays 1 pt if ${S.side==="Yes"?"correct":"the team doesn’t sign them"}.</div>`;
}
async function buy(){
 if(!S.user){location.href="login.html";return}
 const p=P[S.cur];
 if(!(S.amt>0)||S.amt>S.bal)return;
 try{
  const r=await apiAuth("/trade",{player_name:p.n,team:S.t,side:S.side,amount:S.amt});
  S.bal=r.balance;S.pos=r.positions;
  toast("Bought "+S.side+" on "+p.n+" to "+S.t+" at "+r.price_cents+"¢");render();
 }catch(e){toast(e.message)}
}
function port(){
 if(!S.user)return `<h1>Portfolio</h1><div class="empty">Log in to see your portfolio and trade with your 1,000 points.<br><button class="btn2" onclick="location.href='login.html'">Log in or create an account</button></div>`;
 if(!S.pos.length)return `<h1>Portfolio</h1><div class="empty">No positions yet. Open a market and buy your first Yes or No.<br><button class="btn2" onclick="go('home')">Browse markets</button></div>`;
 const c=S.pos.reduce((a,x)=>a+x.cost,0),w=S.pos.filter(x=>!x.done).reduce((a,x)=>a+x.shares,0);
 return `<h1>Portfolio</h1><p class="sub" style="color:var(--mute);margin:-8px 0 16px">${fmt(c)} pts invested · up to ${fmt(w)} pts still to win on open picks</p>
 <div class="wrap"><table><tr><th>Market</th><th>Position</th><th>Shares</th><th>Cost</th><th>To win</th><th>Status</th></tr>${S.pos.map(x=>`<tr><td>${x.player} to ${x.team}</td><td><span class="tag ${x.side}">${x.side}</span></td><td>${x.shares.toFixed(1)}</td><td>${fmt(x.cost)}</td><td>${fmt(x.shares)}</td><td>${x.done?(x.won?`<span class="tag Yes">Won +${fmt(x.shares-x.cost)}</span>`:`<span class="tag No">Lost</span>`)+`<div style="color:var(--mute);font-size:12px">${x.result}</div>`:"Open"}</td></tr>`).join("")}</table></div>`;
}
async function loadLive(){
 try{
  const r=await fetch(API+"/markets?n_simulations=300");if(!r.ok)throw new Error("HTTP "+r.status);
  const d=await r.json();if(!Array.isArray(d.markets))throw new Error("no markets returned");
  const NP=d.markets.map(m=>({n:m.player_name,r:m.role+(m.is_overseas?", overseas":", Indian"),f:FILT[m.role]||"Batter",
   foot:"Base ₹"+(m.base_price_lakhs/100)+" Cr · Est. ₹"+(m.avg_price_cr==null?"—":Number(m.avg_price_cr).toFixed(2))+" Cr",
   o:Object.fromEntries(Object.entries({...m.odds,Unsold:m.unsold}).sort((a,b)=>b[1]-a[1]).map(([t,v])=>[t,Math.min(99,Math.max(1,Math.round(v)))]))}));
  const same=S.src==="live"&&JSON.stringify(NP)===JSON.stringify(P);
  const cur=S.view==="mkt"&&P[S.cur]?P[S.cur].n:null;
  P=NP;S.src="live";
  if(S.view==="mkt"){const i=P.findIndex(x=>x.n===cur);if(i<0){S.view="home";toast("That player has just gone under the hammer")}else{S.cur=i;if(!(S.t in P[i].o))S.t=Object.keys(P[i].o)[0]}}
  if(!same)render();
 }catch(e){console.warn("Market request failed:",e.message);
 if(S.src!=="live"){S.src="error";render()}}
}
let R=[];
function strip(){
 if(!R.length)return "";
 return `<div style="display:flex;gap:8px;overflow-x:auto;margin:-6px 0 16px;padding-bottom:4px">${R.slice(-6).reverse().map(r=>`<div style="border:1px solid var(--line);border-radius:10px;padding:8px 12px;white-space:nowrap;background:var(--surface)"><b>${r.player_name}</b> ${r.sold?"→ "+r.winning_team+" · ₹"+r.price_cr+" Cr":"went unsold"}</div>`).join("")}</div>`;
}
async function loadResults(){
 try{
  const r=await fetch(API+"/results");if(!r.ok)return false;
  const d=await r.json();
  const changed=JSON.stringify(d.results)!==JSON.stringify(R);
  R=d.results;
  return changed;
 }catch(e){return false}
}
const tok=()=>{try{return localStorage.getItem("aiq_token")||sessionStorage.getItem("aiq_token")||""}catch(e){return ""}};
function clearTok(){try{localStorage.removeItem("aiq_token");sessionStorage.removeItem("aiq_token")}catch(e){}}
async function apiAuth(path,body){
 const o={headers:{Authorization:"Bearer "+tok()}};
 if(body!==undefined){o.method="POST";o.headers["Content-Type"]="application/json";o.body=JSON.stringify(body)}
 const r=await fetch(API+path,o);
 const j=await r.json().catch(()=>({}));
 if(!r.ok){if(r.status===401){clearTok();S.user=null;S.bal=0;S.pos=[]}throw new Error(typeof j.detail==="string"?j.detail:"HTTP "+r.status)}
 return j;
}
async function loadMe(){
 if(!tok()){const had=S.user!==null;S.user=null;S.bal=0;S.pos=[];return had}
 try{
  const j=await apiAuth("/me");
  const changed=S.user!==j.username||S.bal!==j.balance||JSON.stringify(S.pos)!==JSON.stringify(j.positions);
  S.user=j.username;S.bal=j.balance;S.pos=j.positions;
  if(j.settled_now)toast(j.settled_now+" position"+(j.settled_now>1?"s":"")+" settled");
  return changed;
 }catch(e){return true}
}
async function logout(){try{await apiAuth("/logout",{})}catch(e){}clearTok();S.user=null;S.bal=0;S.pos=[];S.view==="port"?render():render()}
async function refresh(){const c=await loadResults();const m=await loadMe();await loadLive();if(c||m)render()}
render();
refresh();
setInterval(refresh,15000);