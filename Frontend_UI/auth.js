const API = ["localhost", "127.0.0.1"].includes(location.hostname)
  ? "http://127.0.0.1:8001"
  : "/api";const $=id=>document.getElementById(id);
let mode="login",busy=false;
const tokenNow=()=>{try{return localStorage.getItem("aiq_token")||sessionStorage.getItem("aiq_token")||""}catch(e){return ""}};
const clearTok=()=>{try{localStorage.removeItem("aiq_token");sessionStorage.removeItem("aiq_token")}catch(e){}};

function setMode(m){
 mode=m;
 $("tl").classList.toggle("on",m==="login");$("ts").classList.toggle("on",m==="signup");
 $("go").textContent=m==="login"?"Log in":"Create account";
 $("lead").textContent=m==="login"?"Welcome back. Pick up where you left off.":"Pick a username and a password. You start with 1,000 points.";
 $("pwhint").style.display=m==="signup"?"block":"none";
 $("pw").autocomplete=m==="login"?"current-password":"new-password";
 $("err").textContent="";
}
async function post(path,body){
 const r=await fetch(API+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
 const j=await r.json().catch(()=>({}));
 if(!r.ok)throw new Error(typeof j.detail==="string"?j.detail:Array.isArray(j.detail)?"Please check what you entered.":"Something went wrong ("+r.status+").");
 return j;
}
$("tl").onclick=()=>setMode("login");
$("ts").onclick=()=>setMode("signup");
$("show").onchange=e=>{$("pw").type=e.target.checked?"text":"password"};
$("f").addEventListener("submit",async e=>{
 e.preventDefault();
 if(busy)return;
 const username=$("user").value.trim(),password=$("pw").value,remember=$("rem").checked;
 if(!/^[A-Za-z0-9_]{3,20}$/.test(username)){$("err").textContent="Username must be 3 to 20 characters: letters, numbers or underscore.";return}
 if(password.length<8){$("err").textContent=mode==="signup"?"Password must be at least 8 characters.":"Enter your password (8 characters or more).";return}
 busy=true;$("go").disabled=true;$("err").textContent="";
 try{
  const j=await post(mode==="login"?"/login":"/signup",{username,password,remember});
  try{
   clearTok();
   (remember?localStorage:sessionStorage).setItem("aiq_token",j.token);
   localStorage.setItem("aiq_last_user",j.username);
  }catch(x){}
  location.href="index.html";
 }catch(err){
  $("err").textContent=err.message==="Failed to fetch"?"Can’t reach the server. Is the API running?":err.message;
  busy=false;$("go").disabled=false;
 }
});
$("out").onclick=async()=>{
 try{await fetch(API+"/logout",{method:"POST",headers:{Authorization:"Bearer "+tokenNow()}})}catch(e){}
 clearTok();location.reload();
};
(async()=>{
 try{$("user").value=localStorage.getItem("aiq_last_user")||""}catch(e){}
 if(tokenNow()){
  try{
   const r=await fetch(API+"/me",{headers:{Authorization:"Bearer "+tokenNow()}});
   if(r.ok){const j=await r.json();$("who").textContent=j.username+" · "+Math.round(j.balance).toLocaleString("en-US")+" points";$("already").style.display="block";$("formbox").style.display="none";return}
   clearTok();
  }catch(e){}
 }
 setMode("login");
 if($("user").value)$("pw").focus();else $("user").focus();
})();