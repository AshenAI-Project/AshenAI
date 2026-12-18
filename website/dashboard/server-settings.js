(() => {
 "use strict";
 const id=new URLSearchParams(location.search).get("guild"),status=document.getElementById("status"),save=document.getElementById("save"),lore=document.getElementById("lore");
 let csrf="",channelPersonas=[],channels=[];
 const controls=Array.from(document.querySelectorAll(".content input,.content select,.content textarea,.content button"));
 const setControlsEnabled=enabled=>controls.forEach(control=>{control.disabled=!enabled;});
 setControlsEnabled(false);
 const api=window.location.origin;
 async function request(path,options={}){const r=await fetch(api+path,{...options,credentials:"include",cache:"no-store",headers:{...(options.headers||{}),...(options.body?{"Content-Type":"application/json"}:{})}});const raw=await r.text();let data={};try{data=JSON.parse(raw)}catch{}if(!r.ok)throw Object.assign(new Error(data.message||raw||"Request failed"),{status:r.status});return data;}

 const personaPresets={
  community:"Act as a welcoming community guide. Answer clearly, help members find the right channel or resource, encourage respectful discussion, and avoid making up server rules.",
  study:"Act as a patient study helper. Explain concepts step by step, ask guiding questions when useful, give examples, and help learners understand rather than simply giving unexplained answers.",
  gaming:"Act as a friendly gaming companion. Keep the tone energetic but concise, help with strategies and teamwork, and avoid spoilers unless a member asks for them.",
  support:"Act as a calm support assistant. Ask for the minimum details needed, provide safe troubleshooting steps, never request passwords or private tokens, and escalate account or moderation issues to a human.",
  announcements:"Act as a concise announcements assistant. Prioritize verified details, use clear headings and bullets, and do not invent dates, links, events, or official decisions."
 };
 const draft=document.getElementById("persona-text"),draftPreview=document.getElementById("persona-draft-preview");
 function updateDraftPreview(){draftPreview.textContent=draft.value.trim()||"Your draft preview will appear here.";}
 draft.addEventListener("input",updateDraftPreview);
 document.getElementById("persona-use-preset").addEventListener("click",()=>{const key=document.getElementById("persona-preset").value;if(!key){status.textContent="Choose a starter first.";return;}draft.value=personaPresets[key];updateDraftPreview();status.textContent="Starter loaded into the draft. Edit it before adding the persona.";});
 function renderPersonas(){const box=document.getElementById("persona-list");box.replaceChildren();for(const persona of channelPersonas){const channel=channels.find(c=>String(c.id)===String(persona.channelId));const row=document.createElement("div");row.style.cssText="border:1px solid var(--line);border-radius:10px;padding:12px;display:grid;gap:8px";const heading=document.createElement("strong");heading.textContent="# "+(channel?channel.name:"Unknown channel");const preview=document.createElement("div");preview.className="form-hint";preview.textContent="Active channel instructions";const area=document.createElement("textarea");area.className="form-input";area.rows=3;area.maxLength=1500;area.value=persona.text;const live=document.createElement("div");live.style.cssText="border:1px solid var(--line);border-radius:8px;padding:10px;white-space:pre-wrap";live.textContent=persona.text;area.addEventListener("input",()=>{persona.text=area.value;live.textContent=area.value||"No channel-specific instructions.";});const remove=document.createElement("button");remove.type="button";remove.className="btn btn-secondary";remove.textContent="Remove";remove.addEventListener("click",()=>{channelPersonas=channelPersonas.filter(p=>String(p.channelId)!==String(persona.channelId));renderPersonas();});row.append(heading,preview,area,live,remove);box.append(row);}}
 document.getElementById("persona-add").addEventListener("click",()=>{const channelId=document.getElementById("persona-channel").value,text=draft.value.trim();if(!channelId||!text){status.textContent="Choose a text channel and enter its persona instructions.";return;}const existing=channelPersonas.find(p=>String(p.channelId)===String(channelId));if(existing)existing.text=text;else channelPersonas.push({channelId:String(channelId),text});draft.value="";updateDraftPreview();renderPersonas();status.textContent="Channel persona staged. Save server settings to apply it.";});
 async function load(){
  if(!id||! /^\d+$/.test(id)){status.textContent="Open Server Settings from My Servers after signing in.";setControlsEnabled(false);return;}
  try{
   csrf=(await request("/api/v1/me")).csrfToken||"";
   const data=await request("/api/v1/servers/"+encodeURIComponent(id)+"/settings");
   channels=data.channels||[];
   document.getElementById("title").textContent=data.server.name+" · Settings";
   const settings=data.settings||{};
   const keys=await request("/api/v1/dashboard/keys");
   const providerSelect=document.getElementById("aiProvider");
   providerSelect.innerHTML='<option value="">No server override — use member settings</option>'+(keys.keys||[]).filter(k=>k.status==="saved").map(k=>'<option value="'+String(k.provider).replace(/[^a-z0-9_-]/gi,"")+'">'+String(k.provider).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))+'</option>').join("");
   const select=document.getElementById("allowed"),qotdSelect=document.getElementById("qotdChannel"),personaSelect=document.getElementById("persona-channel");
   for(const c of channels){if(c.type!=="text")continue;const option=document.createElement("option");option.value=c.id;option.textContent="# "+c.name;select.append(option);const qotdOption=document.createElement("option");qotdOption.value=c.id;qotdOption.textContent="# "+c.name;qotdSelect.append(qotdOption);const personaOption=document.createElement("option");personaOption.value=c.id;personaOption.textContent="# "+c.name;personaSelect.append(personaOption);}
   select.value=settings.allowedChannelId||"";
   document.getElementById("qotdChannel").value=settings.qotdChannelId||"";
   document.getElementById("keyguard").checked=!!settings.keyguard;
   document.getElementById("autothread").checked=!!settings.autoThread;
   lore.value=settings.lore||"";
   channelPersonas=(settings.channelPersonas||[]).map(p=>({channelId:String(p.channelId),text:String(p.text||"")}));
   renderPersonas();
   document.getElementById("systemPrompt").value=settings.systemPrompt||"";
   document.getElementById("personality").value=settings.defaultPersonality||"friendly";
   if(settings.aiProvider&&!Array.from(providerSelect.options).some(o=>o.value===settings.aiProvider)){const option=document.createElement("option");option.value=settings.aiProvider;option.textContent=settings.aiProvider+" (configured by another manager)";providerSelect.append(option);}
   providerSelect.value=settings.aiProvider||"";window.AshenProviderIcons?.refresh(providerSelect);
   document.getElementById("aiModel").value=settings.aiModel||"";
   document.getElementById("personalFallback").checked=!!settings.allowPersonalFallback;
   document.getElementById("globalFree").checked=!!settings.allowGlobalFree;
   document.getElementById("count").textContent=lore.value.length;
   setControlsEnabled(true);
   status.textContent="Live settings loaded. Your permissions were checked with Discord.";
  }catch(e){
   csrf="";
   setControlsEnabled(false);
   status.textContent=e.status===401?"Sign in with Discord to view and edit this server's settings.":e.message;
  }
 }
 lore.addEventListener("input",()=>document.getElementById("count").textContent=lore.value.length);
 save.onclick=async()=>{save.disabled=true;status.textContent="Rechecking permissions and saving…";try{await request("/api/v1/servers/"+encodeURIComponent(id)+"/settings",{method:"PUT",headers:{"X-CSRF-Token":csrf},body:JSON.stringify({allowedChannelId:document.getElementById("allowed").value||null,qotdChannelId:document.getElementById("qotdChannel").value||null,keyguard:document.getElementById("keyguard").checked,autoThread:document.getElementById("autothread").checked,lore:lore.value,systemPrompt:document.getElementById("systemPrompt").value,defaultPersonality:document.getElementById("personality").value,aiProvider:document.getElementById("aiProvider").value,aiModel:document.getElementById("aiModel").value,allowPersonalFallback:document.getElementById("personalFallback").checked,allowGlobalFree:document.getElementById("globalFree").checked,channelPersonas:channelPersonas.map(p=>({channelId:String(p.channelId),text:p.text}))})});status.textContent="Server settings saved."; }catch(e){if(e.status===401){csrf="";setControlsEnabled(false);}status.textContent=e.message;}finally{save.disabled=!csrf;}};
 load();
})();