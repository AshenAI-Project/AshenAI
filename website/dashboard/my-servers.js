(() => {
 "use strict";
 const root=document.getElementById("servers"),message=document.getElementById("message"),badge=document.getElementById("state");
 const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
 async function load(){
  try{
   if(!window.AshenAI?.api)throw new Error("Dashboard API client is unavailable.");
   const result=await window.AshenAI.api("/api/v1/servers");
   const servers=Array.isArray(result.servers)?result.servers:[];
   badge.textContent="Live Discord permissions";badge.className="badge badge-ok";
   message.textContent=servers.length?servers.length+" manageable server"+(servers.length===1?"":"s")+" with AshenAI installed.":"No manageable servers with AshenAI installed were found.";
   root.innerHTML=servers.map(s=>'<article class="server-card"><div class="server-icon">'+(s.iconUrl?'<img src="'+esc(s.iconUrl)+'" alt="">':esc((s.name||"?").slice(0,1).toUpperCase()))+'</div><div><h2>'+esc(s.name)+'</h2><p>'+esc(s.memberCount==null?"Member count unavailable":Number(s.memberCount).toLocaleString()+" members")+'</p><span class="server-state">Manage Server permission verified</span><div style="margin-top:8px"><a class="btn btn-secondary btn-sm" href="server-settings.html?guild='+encodeURIComponent(s.id)+'">Configure</a></div></div></article>').join("");
  }catch(e){badge.textContent="Unavailable";badge.className="badge badge-warn";message.textContent=e.status===401?"Sign in again with Discord and grant the server-list permission.":e.message||"Could not load servers.";}
 }
 load();
})();