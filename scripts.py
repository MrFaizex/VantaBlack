"""Pages and JavaScript injected into pages."""
from __future__ import annotations

import json
from boot import BASE_DIR
from i18n import T
from language import NATIVE_DARK_PATTERNS


WEBRTC_JS = """(function(){try{
["RTCPeerConnection","webkitRTCPeerConnection","RTCDataChannel"].forEach(function(n){
  try{Object.defineProperty(window,n,{value:undefined,configurable:true,writable:true});}catch(e){}
});
}catch(e){}})();"""

TZ_JS = """(function(){try{
var TZ="Europe/Amsterdam",DTF=Intl.DateTimeFormat;
if(new DTF().resolvedOptions().timeZone===TZ)return;
var probe=new DTF("en-US",{timeZone:TZ,hourCycle:"h23",year:"numeric",month:"numeric",
  day:"numeric",hour:"numeric",minute:"numeric",second:"numeric"});
function offsetMin(ms){
  var p=probe.formatToParts(new Date(ms)),o={};
  for(var i=0;i<p.length;i++)o[p[i].type]=parseInt(p[i].value,10);
  var wall=Date.UTC(o.year,o.month-1,o.day,o.hour%24,o.minute,o.second);
  return Math.round((wall-Math.floor(ms/1000)*1000)/60000);
}
Date.prototype.getTimezoneOffset=function(){var t=this.getTime();return isNaN(t)?NaN:-offsetMin(t);};
function Patched(locales,options){
  var opts=options;
  if(opts===undefined||opts===null||opts.timeZone===undefined){opts=Object.assign({},opts||{},{timeZone:TZ});}
  return new DTF(locales,opts);
}
Patched.prototype=DTF.prototype;
Patched.supportedLocalesOf=DTF.supportedLocalesOf;
Intl.DateTimeFormat=Patched;
["toLocaleString","toLocaleDateString","toLocaleTimeString"].forEach(function(n){
  var orig=Date.prototype[n];
  Date.prototype[n]=function(l,opt){opt=Object.assign({},opt||{});
    if(opt.timeZone===undefined)opt.timeZone=TZ;return orig.call(this,l,opt);};
});
}catch(e){}})();"""

AD_DOMAINS = frozenset("""
doubleclick.net googlesyndication.com googleadservices.com google-analytics.com
adservice.google.com pagead2.googlesyndication.com stats.g.doubleclick.net 2mdn.net
adnxs.com adsrvr.org amazon-adsystem.com criteo.com criteo.net taboola.com outbrain.com
scorecardresearch.com quantserve.com quantcount.com rubiconproject.com pubmatic.com
openx.net casalemedia.com indexww.com moatads.com adform.net advertising.com
yieldmo.com smartadserver.com teads.tv mgid.com marketgid.com revcontent.com zedo.com
bidswitch.net contextweb.com lijit.com sharethrough.com triplelift.com 33across.com
media.net adcolony.com applovin.com unityads.unity3d.com inmobi.com mopub.com
chartboost.com vungle.com an.facebook.com hotjar.com hotjar.io mixpanel.com
cdn.segment.com api.segment.io amplitude.com fullstory.com mouseflow.com crazyegg.com
mc.yandex.ru mc.yandex.com an.yandex.ru yandexadexchange.net adfox.yandex.ru
awaps.yandex.net yabs.yandex.ru bs.yandex.ru ads.twitter.com analytics.twitter.com
static.ads-twitter.com ads.linkedin.com px.ads.linkedin.com snap.licdn.com
analytics.tiktok.com ads.tiktok.com ads.pinterest.com ads.yahoo.com gemini.yahoo.com
bat.bing.com clarity.ms alb.reddit.com events.reddit.com adsafeprotected.com
doubleverify.com serving-sys.com flashtalking.com innovid.com tremorhub.com
spotxchange.com springserve.com imrworldwide.com chartbeat.net krxd.net bluekai.com
demdex.net everesttech.net agkn.com rlcdn.com tapad.com liadm.com id5-sync.com
crwdcntrl.net exelator.com mathtag.com rfihub.com bidr.io adsymptotic.com ml314.com
sitescout.com 360yield.com popads.net popcash.net propellerads.com adsterra.com
exoclick.com juicyads.com trafficjunky.net clickadu.com hilltopads.net onclickads.net
ad-maven.com adition.com a-ads.com coinzilla.com bidvertiser.com adblade.com
ad.mail.ru top-fwz1.mail.ru rs.mail.ru adriver.ru begun.ru adx.ws adroll.com
perfectaudience.com rtbhouse.com yahoo-ads.com adtechus.com adtech.com
smaato.net admob.com googleadapis.com adcash.com adspyglass.com mediavine.com
adthrive.com ezoic.net ezoic.com sovrn.com sovrn.co gumgum.com undertone.com
conversantmedia.com media6degrees.com nexac.com tribalfusion.com atdmt.com
mookie1.com omtrdc.net 2o7.net statcounter.com histats.com cloudfront-labs.com
bounceexchange.com bouncex.net lkqd.net lkqd.com yieldlab.net improvedigital.com
richaudience.com ogury.co adhigh.net connatix.com primis.tech vidazoo.com
""".split())

HOME_TEMPLATE = """<!doctype html><html><head><meta charset="utf-8"><meta name="color-scheme" content="dark"><title>New Tab</title>
<style>
:root{color-scheme:dark}
html,body{height:100%;margin:0;overflow:hidden;background:#000;color:#F2F2F4;
font-family:Inter,'Segoe UI Variable','Segoe UI','Helvetica Neue',Arial,sans-serif}
body{display:flex;flex-direction:column;align-items:center;justify-content:center;position:relative}
.glow{position:absolute;width:640px;height:640px;left:50%;top:50%;margin:-380px 0 0 -320px;pointer-events:none;
background:radial-gradient(closest-side,rgba(255,255,255,.085),rgba(255,255,255,0) 70%);
animation:breathe 7s ease-in-out infinite}
.logo{width:148px;height:148px;position:relative;animation:rise .9s cubic-bezier(.16,1,.3,1) both,float 7s ease-in-out .9s infinite;
filter:drop-shadow(0 22px 40px rgba(0,0,0,.9))}
h1{position:relative;letter-spacing:.62em;font-weight:300;font-size:21px;margin:34px -.62em 0 0;
animation:rise .9s cubic-bezier(.16,1,.3,1) .12s both}
.chips{position:relative;display:flex;gap:10px;margin-top:26px}
.chips span{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:#8D8D95;padding:8px 14px;
border:1px solid #26262A;border-radius:999px;background:linear-gradient(#151517,#0D0D0F);
animation:rise .8s cubic-bezier(.16,1,.3,1) both}
.chips span:nth-child(1){animation-delay:.26s}.chips span:nth-child(2){animation-delay:.34s}.chips span:nth-child(3){animation-delay:.42s}
@keyframes rise{from{opacity:0;transform:translateY(16px) scale(.98)}to{opacity:1;transform:none}}
@keyframes float{0%,100%{transform:translateY(0)}50%{transform:translateY(-7px)}}
@keyframes breathe{0%,100%{opacity:.55;transform:scale(.96)}50%{opacity:1;transform:scale(1.04)}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}
</style></head><body>
<div class="glow"></div>
<img class="logo" alt="" src="__LOGO__">
<h1>VANTABLACK</h1>
<div class="chips"><span>__C1__</span><span>__C2__</span><span>__C3__</span></div>
</body></html>"""


def home_html() -> str:
    import base64
    src = ""
    try:
        data = (BASE_DIR / "logo_mark.png").read_bytes()
        src = "data:image/png;base64," + base64.b64encode(data).decode("ascii")
    except OSError:
        pass
    page = HOME_TEMPLATE.replace("__LOGO__", src)
    for tag, text in (("__C1__", "No history"), ("__C2__", "No cache"), ("__C3__", "No trackers")):
        page = page.replace(tag, T(text))
    return page.replace("<title>New Tab</title>", f"<title>{T('New Tab')}</title>")

DARK_CSS = (
    ":root{color-scheme:dark!important}"
    "html,body{background-color:#000!important}"
)

DARK_JS = """(function(){
var h=(location.hostname||"").toLowerCase();
var P=__PATTERNS__,X=__EXTRA__;
function native(){
  for(var i=0;i<P.length;i++){if(new RegExp(P[i]).test(h))return true;}
  var parts=h.split(".");
  for(var j=0;j<parts.length;j++){if(X.indexOf(parts.slice(j).join("."))>-1)return true;}
  return false;
}
if(h&&native())return;   // the site has its own dark theme: leave it alone
var css=__CSS__;
function add(){
  if(document.getElementById('__vb_dark'))return;
  var s=document.createElement('style');s.id='__vb_dark';s.textContent=css;
  (document.head||document.documentElement).appendChild(s);
}
if(document.documentElement){add();}
else{new MutationObserver(function(m,o){if(document.documentElement){o.disconnect();add();}})
  .observe(document,{childList:true});}
})();"""


def dark_js(extra_hosts=()) -> str:
    return (
        DARK_JS.replace("__PATTERNS__", json.dumps(list(NATIVE_DARK_PATTERNS)))
        .replace("__EXTRA__", json.dumps(sorted(extra_hosts)))
        .replace("__CSS__", json.dumps(DARK_CSS))
    )

ADSTUB_JS = """(function(){try{
if(!window.adsbygoogle){window.adsbygoogle={loaded:true,push:function(){}};}
window.canRunAds=true;window.isAdBlockActive=false;
}catch(e){}})();"""

IDENTITY_JS = """(function(){try{
var M="__MAJOR__",F="__FULL__";
var brands=[{brand:"Chromium",version:M},{brand:"Google Chrome",version:M},{brand:"Not_A Brand",version:"24"}];
var full=[{brand:"Chromium",version:F},{brand:"Google Chrome",version:F},{brand:"Not_A Brand",version:"24.0.0.0"}];
var data={brands:brands,mobile:false,platform:"Windows",
 getHighEntropyValues:function(h){return Promise.resolve({brands:brands,mobile:false,platform:"Windows",
  platformVersion:"15.0.0",architecture:"x86",bitness:"64",model:"",uaFullVersion:F,fullVersionList:full,wow64:false});},
 toJSON:function(){return {brands:brands,mobile:false,platform:"Windows"};}};
Object.defineProperty(Navigator.prototype,"userAgentData",{get:function(){return data;},configurable:true});
Object.defineProperty(Navigator.prototype,"platform",{get:function(){return "Win32";},configurable:true});
}catch(e){}})();"""

CAPTURE_JS = """(function(){
if(window.__vbCap)return;window.__vbCap=true;
var MARK="__VANTABLACK_CRED__";
function grab(form){
  var pw=form.querySelector('input[type=password]');
  if(!pw||!pw.value)return;
  var ok=['text','email','tel',''];
  var cands=[].slice.call(form.querySelectorAll('input')).filter(function(i){
    return ok.indexOf((i.type||'').toLowerCase())>-1&&i.value;});
  var before=cands.filter(function(i){return pw.compareDocumentPosition(i)&Node.DOCUMENT_POSITION_PRECEDING;});
  var u=before.length?before[before.length-1]:(cands[0]||{value:''});
  console.log(MARK+JSON.stringify({u:u.value,p:pw.value}));
}
document.addEventListener('submit',function(e){if(e.target&&e.target.querySelector)grab(e.target);},true);
document.addEventListener('click',function(e){
  var b=e.target.closest&&e.target.closest('button,input[type=submit]');
  if(b&&b.form)grab(b.form);},true);
})();"""

FILL_JS = """(function(u,p){
function setVal(el,v){
  var d=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value');
  d.set.call(el,v);
  el.dispatchEvent(new Event('input',{bubbles:true}));
  el.dispatchEvent(new Event('change',{bubbles:true}));
}
var pws=[].slice.call(document.querySelectorAll('input[type=password]'));
var pw=pws.filter(function(e){return e.offsetParent!==null;})[0]||pws[0];
if(!pw)return false;
var all=[].slice.call(document.querySelectorAll('input'));
var idx=all.indexOf(pw),user=null;
for(var i=idx-1;i>=0;i--){
  var t=(all[i].type||'text').toLowerCase();
  if(['text','email','tel'].indexOf(t)>-1){user=all[i];break;}
}
if(user&&u)setVal(user,u);
setVal(pw,p);
return true;
})(%s,%s)"""
