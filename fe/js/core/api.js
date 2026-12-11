// Evaluation flow and optional backend connection
const CFG=Object.assign({apiBase:"",poll:2000,paths:{submit:"/evaluations",status:id=>"/evaluations/"+id}},window.AMJ_CONFIG||{});
const STAGES=["Uploading audio","Transcribing speech","Analysing fluency & intonation","Scoring with the model"];
const wait=ms=>new Promise(z=>setTimeout(z,ms));
function fromApi(s){const a=s.scores||{},m=s.metrics||{};return{overall:Math.round(sc(a.total??a.overall??0)),fluency:Math.round(sc(a.fluency??0)),intonation:Math.round(sc(a.intonation??a.prosodic??0)),grammar:Math.round(sc(a.grammar??0)),vocabulary:Math.round(sc(a.vocabulary??0)),wpm:m.wpm??0,fillers:m.fillers??0,words:m.words??0,uniq:m.unique_words??0,vocal:{avgVolume:0,variation:m.variation??0,pausePct:m.pause_pct??0},topic:S.topic[0],transcript:s.transcript||"",date:Date.now(),engine:"wav2vec2 model"}}
async function remote(D,draw){const h=S.user&&S.user.token?{Authorization:"Bearer "+S.user.token}:{},fd=new FormData();fd.append("audio",new Blob(D.ch,{type:D.mr&&D.mr.mimeType||"audio/webm"}),"answer.webm");fd.append("question",S.topic[0]);draw(0);
const r=await fetch(CFG.apiBase+CFG.paths.submit,{method:"POST",body:fd,headers:h});if(!r.ok)throw new Error("Upload failed ("+r.status+")");const{id}=await r.json();
for(let n=1;;n=Math.min(n+1,3)){await wait(CFG.poll);const s=await(await fetch(CFG.apiBase+CFG.paths.status(id),{headers:h})).json();if(s.status=="failed")throw new Error(s.error||"Evaluation failed");if(s.status=="done")return fromApi(s);draw(n)}}
