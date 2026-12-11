// App shell, navigation and start-up
const NAV=[["dashboard","Dashboard","home"],["challenge","Speaking Challenge","bolt"],["results","My Results","bars"],["progress","Progress","trend"],["coach","AI Coach","bot"],["settings","Settings","sl"]];
function render(){const a=document.getElementById("app");window.scrollTo(0,0);
if(S.page=="landing")return a.innerHTML=V.landing();if(S.page=="login"||!S.user)return a.innerHTML=V.login();
const c=S.page=="session"?"challenge":S.page;
a.innerHTML=`<div class="shell"><div class="scrim${S.open?" open":""}" data-a="menu"></div><aside class="side${S.open?" open":""}">${logo(1)}<nav>${NAV.map(([k,n,i])=>`<button class="nav${c==k?" on":""}" data-a="go" data-v="${k}">${I(i,19)}${n}</button>`).join("")}</nav><div class="me"><span class="av">${ini(S.user.name)}</span><div><b style="font-size:14px">${S.user.name}</b><small>Student</small></div></div><button class="nav lo" data-a="out">${I("out",19)}Log out</button></aside>
<div><div class="mb"><button class="ib" data-a="menu" aria-label="Menu">${I("menu")}</button>${logo()}<span class="av">${ini(S.user.name)}</span></div><main class="pg">${V[S.page]()}</main></div></div>`}
function go(p){stopRec();S.page=p;S.open=false;S.err="";S.er=null;S.keep=null;render()}
render();
