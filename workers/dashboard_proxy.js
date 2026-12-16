const REQUEST_AAD = new TextEncoder().encode("ashenai-dashboard-proxy-request-v1");
const RESPONSE_AAD = new TextEncoder().encode("ashenai-dashboard-proxy-response-v1");
const ALLOWED_ORIGINS = new Set(["https://ashenai-website.pages.dev", "https://resheeruu.github.io"]);
const ALLOWED_ROUTES = new Set([
  "GET /auth/discord", "GET /auth/discord/callback", "GET /api/v1/me",
  "GET /api/v1/dashboard/overview", "GET /api/v1/dashboard/keys",
  "GET /api/v1/dashboard/settings", "POST /api/v1/logout",
]);
function decodeBase64Url(value) {
  const normalized=value.replace(/-/g,"+").replace(/_/g,"/");
  const padded=normalized+"=".repeat((4-normalized.length%4)%4);
  const binary=atob(padded);
  return Uint8Array.from(binary,c=>c.charCodeAt(0));
}
function encodeBase64(bytes) {
  let binary=""; for(let i=0;i<bytes.length;i++) binary+=String.fromCharCode(bytes[i]);
  return btoa(binary);
}
async function cryptoKey(secret) {
  const raw=decodeBase64Url(secret);
  if(raw.byteLength!==32) throw new Error("Invalid proxy key");
  return crypto.subtle.importKey("raw",raw,{name:"AES-GCM"},false,["encrypt","decrypt"]);
}
async function encrypt(value,secret,aad) {
  const nonce=crypto.getRandomValues(new Uint8Array(12)), key=await cryptoKey(secret);
  const plain=new TextEncoder().encode(JSON.stringify(value));
  const cipher=new Uint8Array(await crypto.subtle.encrypt({name:"AES-GCM",iv:nonce,additionalData:aad},key,plain));
  const combined=new Uint8Array(nonce.length+cipher.length); combined.set(nonce,0); combined.set(cipher,nonce.length);
  return combined;
}
async function decrypt(bytes,secret,aad) {
  if(bytes.byteLength<29) throw new Error("Invalid encrypted response");
  const raw=new Uint8Array(bytes), nonce=raw.slice(0,12), cipher=raw.slice(12), key=await cryptoKey(secret);
  const plain=await crypto.subtle.decrypt({name:"AES-GCM",iv:nonce,additionalData:aad},key,cipher);
  return JSON.parse(new TextDecoder().decode(plain));
}
function corsHeaders(origin) {
  const h=new Headers({"Cache-Control":"no-store","X-Content-Type-Options":"nosniff","Referrer-Policy":"strict-origin-when-cross-origin","Vary":"Origin"});
  if(origin && ALLOWED_ORIGINS.has(origin)) {
    h.set("Access-Control-Allow-Origin",origin); h.set("Access-Control-Allow-Credentials","true");
    h.set("Access-Control-Allow-Methods","GET, POST, OPTIONS");
    h.set("Access-Control-Allow-Headers","Content-Type, X-CSRF-Token"); h.set("Access-Control-Max-Age","600");
  }
  return h;
}
function json(data,status,origin) {
  const h=corsHeaders(origin); h.set("Content-Type","application/json; charset=utf-8");
  return new Response(JSON.stringify(data),{status,headers:h});
}
function decodeBody(value) {
  const binary=atob(value||""); return Uint8Array.from(binary,c=>c.charCodeAt(0));
}
export default {
  async fetch(request,env) {
    const url=new URL(request.url), origin=request.headers.get("Origin")||"";
    if(origin && !ALLOWED_ORIGINS.has(origin)) return json({error:"origin_not_allowed"},403,"");
    if(url.pathname==="/health") return json({status:"ok",service:"ashenai-dashboard-edge"},200,origin);
    if(request.method==="OPTIONS") return new Response(null,{status:204,headers:corsHeaders(origin)});
    if(!ALLOWED_ROUTES.has(request.method+" "+url.pathname)) return json({error:"not_found"},404,origin);
    if(!env.DASHBOARD_PROXY_SECRET_B64 || !env.DASHBOARD_ORIGIN_API) return json({error:"gateway_not_configured"},503,origin);
    const headers={};
    for(const name of ["cookie","origin","x-csrf-token","content-type","accept"]) {
      const value=request.headers.get(name); if(value!==null) headers[name]=value;
    }
    const body=request.body?new Uint8Array(await request.arrayBuffer()):new Uint8Array();
    const envelope={method:request.method,path:url.pathname,query:url.search.startsWith("?")?url.search.slice(1):"",headers,body:encodeBase64(body)};
    try {
      const encryptedRequest=await encrypt(envelope,env.DASHBOARD_PROXY_SECRET_B64,REQUEST_AAD);
      const originUrl=new URL("/__edge_proxy",env.DASHBOARD_ORIGIN_API);
      const upstream=await fetch(originUrl,{method:"POST",headers:{"Content-Type":"application/octet-stream","Cache-Control":"no-store"},body:encryptedRequest,redirect:"manual"});
      if(!upstream.ok) return json({error:"dashboard_origin_unavailable"},502,origin);
      const payload=await decrypt(await upstream.arrayBuffer(),env.DASHBOARD_PROXY_SECRET_B64,RESPONSE_AAD);
      const responseHeaders=corsHeaders(origin);
      for(const [name,value] of payload.headers||[]) {
        const lower=String(name).toLowerCase();
        if(["content-length","transfer-encoding","connection","keep-alive","access-control-allow-origin","access-control-allow-credentials"].includes(lower)) continue;
        responseHeaders.append(name,value);
      }
      const responseBody=decodeBody(payload.body);
      return new Response(responseBody.byteLength?responseBody:null,{status:Number(payload.status)||502,headers:responseHeaders});
    } catch {
      return json({error:"dashboard_gateway_error"},502,origin);
    }
  },
};
