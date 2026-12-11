// Page: session
V.session=()=>`<section class="card ses"><div class="hd"><button class="ib" data-a="back2" aria-label="Kembali">${I("back")}</button><h1 style="font-size:21px">Speaking Session</h1><span class="pill" id="tm">${I("clock",16)} 02:00</span></div><p class="m"><b style="color:var(--t)">${S.topic[0]}</b></p>
<div class="stage"><span class="halo h1" id="h1"></span><span class="halo h2" id="h2"></span><button class="mic" id="mic" data-a="rec" aria-label="Rekam">${I("mic",46)}</button></div><p id="hint" style="font-weight:600">Tap to Start Recording</p>
<div class="wave" id="wv">${"<i></i>".repeat(48)}</div><p class="tip">${I("bulb",16)} Speak clearly and naturally</p><p class="lt" id="lt" hidden></p><div id="rv" style="display:flex;flex-direction:column;gap:14px;align-items:center;width:100%"></div><p class="err" id="se" role="alert"></p></section>`;
function submit2(){const rv=document.getElementById("rv"),draw=n=>{rv.innerHTML=`<ol class="stg">${STAGES.map((t,i)=>`<li class="${i<n?"done":i==n?"now":""}">${i<n?I("check",14):i==n?"<span class=\"spin sm\"></span>":""}${t}</li>`).join("")}</ol>`};
document.getElementById("hint").textContent="Processing\u2026";draw(0);
if(!CFG.apiBase){(async()=>{for(let i=1;i<4;i++){await wait(650);draw(i)}await wait(650);process(S.pend)})();return}
remote(S.pend,draw).then(done).catch(e=>{review(S.pend);document.getElementById("se").textContent=e.message+". Check the API settings or try again."})}
function done(r){S.hist.push(r);S.last=r;wr("amj_h",S.hist);S.page="results";render()}
let R=null;
let tmr=null;
function stopRec(){if(R){R.stop();R=null}clearInterval(tmr)}
async function rec(){if(R)return finish();const e=document.getElementById("se");e.textContent="";
try{const st=await navigator.mediaDevices.getUserMedia({audio:true}),ctx=new AudioContext(),an=ctx.createAnalyser();an.fftSize=1024;ctx.createMediaStreamSource(st).connect(an);const buf=new Uint8Array(an.fftSize),D={fr:[],conf:[],fin:"",all:"",left:120,noSR:false};
const iv=setInterval(()=>{an.getByteTimeDomainData(buf);const r=Math.sqrt(buf.reduce((a,b)=>a+(b-128)**2,0)/buf.length)/128,l=Math.min(1,r*6);D.fr.push(r);
document.getElementById("h1").style.transform=`scale(${1+l*.2})`;document.getElementById("h2").style.transform=`scale(${1+l*.12})`;document.querySelectorAll("#wv i").forEach((b,i)=>b.style.height=6+l*34*Math.abs(Math.sin(i*.7+l*8))+"px")},100);
const SR=window.SpeechRecognition||window.webkitSpeechRecognition;let sr;
if(SR){sr=new SR();sr.lang="en-US";sr.continuous=true;sr.interimResults=true;sr.onresult=ev=>{let it="";for(let i=ev.resultIndex;i<ev.results.length;i++){const x=ev.results[i];if(x.isFinal){D.fin+=x[0].transcript+". ";D.conf.push(x[0].confidence)}else it+=x[0].transcript}D.all=D.fin+it;const t=document.getElementById("lt");t.hidden=false;t.textContent=D.all};sr.onend=()=>{if(R)try{sr.start()}catch{}};sr.start()}else D.noSR=true;
const ch=[];let mr;try{mr=new MediaRecorder(st);mr.ondataavailable=ev=>ch.push(ev.data);mr.start()}catch{}D.ch=ch;D.mr=mr;document.getElementById("rv").innerHTML="";R={D,stop:()=>{clearInterval(iv);try{sr&&sr.stop()}catch{}try{mr&&mr.state!="inactive"&&mr.stop()}catch{}st.getTracks().forEach(t=>t.stop());ctx.close()}};
document.getElementById("mic").classList.add("live");document.getElementById("hint").textContent="Recording… tap to finish";
tmr=setInterval(()=>{D.left--;const m=document.getElementById("tm");if(m)m.innerHTML=`${I("clock",16)} ${String(Math.floor(D.left/60)).padStart(2,"0")}:${String(D.left%60).padStart(2,"0")}`;if(D.left<=0)finish()},1000)
}catch{e.textContent="Microphone access was blocked. Allow the mic in your browser settings and try again."}}
function review(D){S.pend=D;const m=document.getElementById("mic");if(!m)return;m.classList.remove("live");document.getElementById("hint").textContent="Review your answer";document.getElementById("rv").innerHTML=`${D.url?`<audio controls src="${D.url}" style="width:100%;max-width:420px"></audio>`:""}<div class="row" style="justify-content:center"><button class="btn l" data-a="redo">Re-record</button><button class="btn" data-a="submit2">Submit for analysis ${I("arrow",16)}</button></div>`}
function finish(){if(!R)return;const D=R.D;if(D.mr&&D.mr.state!="inactive")D.mr.onstop=()=>{D.url=URL.createObjectURL(new Blob(D.ch,{type:D.mr.mimeType||"audio/webm"}));review(D)};stopRec();if(!D.mr)review(D)}
function process(D){const f=D.fr,vo=f.filter(v=>v>.02),n=vo.length||1,mean=vo.reduce((a,b)=>a+b,0)/n,sd=Math.sqrt(vo.reduce((a,b)=>a+(b-mean)**2,0)/n);
const vocal={avgVolume:Math.round(mean*600),variation:Math.min(100,Math.round(sd/(mean||1)*100)),pausePct:Math.round((1-vo.length/(f.length||1))*100)},dur=Math.max(1,Math.round(f.length/10)),txt=(D.fin||D.all||"").trim();
if(txt.split(/\s+/).filter(Boolean).length<3){document.getElementById("se").textContent=D.noSR?"This browser can’t transcribe speech. Please use Chrome or Edge.":"We couldn’t hear enough speech. Check your microphone and try again.";document.getElementById("mic").classList.remove("live");document.getElementById("hint").textContent="Tap to Start Recording";document.getElementById("rv").innerHTML="";return}
const conf=D.conf.length?D.conf.reduce((a,b)=>a+b,0)/D.conf.length:.8,r={...analyze(txt,dur,vocal,conf),topic:S.topic[0],transcript:txt};
done(r)}
