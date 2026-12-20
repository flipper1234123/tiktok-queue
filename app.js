const $ = s => document.querySelector(s);
let accounts = JSON.parse(localStorage.getItem("lr_accounts") || "[]");
let videos = JSON.parse(localStorage.getItem("lr_videos") || "[]");
function save(){localStorage.setItem("lr_accounts",JSON.stringify(accounts));localStorage.setItem("lr_videos",JSON.stringify(videos));render();}
function render(){
  $("#accountCount").textContent=accounts.length;
  $("#watchLabel").textContent=`${accounts.length} Accounts`;
  $("#videoCount").textContent=`${videos.length} Videos`;
  $("#accounts").innerHTML=accounts.length?accounts.map((a,i)=>`<div class="account"><div><div class="account-name">${escapeHtml(a)}</div><div class="sub">In deiner Beobachtungsliste · keine Live-Prüfung aktiv</div></div><button class="remove" data-remove="${i}">Entfernen</button></div>`).join(""):'<div class="empty">Noch keine Accounts hinzugefügt.</div>';
  $("#videos").innerHTML=videos.length?videos.map((v,i)=>`<div class="video"><div><div class="account-name">${escapeHtml(v.name)}</div><div class="sub">${escapeHtml(v.size)} · lokal ausgewählt</div></div><button class="remove" data-video="${i}">Entfernen</button></div>`).join(""):'<div class="empty">Noch keine Videos in deiner Bibliothek.</div>';
}
function escapeHtml(s){return String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
$("#accountForm").addEventListener("submit",e=>{e.preventDefault();let n=$("#username").value.trim().replace(/^@/,"");if(!n)return;if(!accounts.some(x=>x.toLowerCase()===n.toLowerCase()))accounts.push("@"+n);$("#username").value="";save();});
document.addEventListener("click",e=>{if(e.target.dataset.remove!==undefined){accounts.splice(+e.target.dataset.remove,1);save();}if(e.target.dataset.video!==undefined){videos.splice(+e.target.dataset.video,1);save();}});
$("#videoInput").addEventListener("change",e=>{for(const f of e.target.files){videos.push({name:f.name,size:(f.size/1024/1024).toFixed(1)+" MB"});}save();e.target.value="";});
if("serviceWorker" in navigator) window.addEventListener("load",()=>navigator.serviceWorker.register("./sw.js").catch(()=>{}));
render();