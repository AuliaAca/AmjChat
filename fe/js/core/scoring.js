// Speech scoring, tips and insights (browser heuristics)
const FIL=["um","uh","like","you know","actually","basically","i mean"];
function analyze(t,secs,v,conf){const w=t.toLowerCase().match(/[a-z']+/g)||[],n=w.length,wpm=Math.round(n/(Math.max(secs,1)/60)),low=t.toLowerCase(),f=FIL.reduce((a,x)=>a+low.split(x).length-1,0),u=new Set(w).size,sn=t.split(/[.!?]+/).filter(s=>s.trim()).length||1;
const fluency=cl(100-Math.abs(wpm-130)*.5-f*4-v.pausePct*.6),vocabulary=cl(40+(n?u/n:0)*70+Math.min(n,120)*.1),grammar=cl(95-Math.abs(n/sn-14)*1.8-(n<20?15:0)),intonation=cl(.7*(100-Math.abs(v.variation-55)*1.2)+.3*conf*100);
return{overall:cl((fluency+vocabulary+grammar+intonation)/4),fluency,vocabulary,grammar,intonation,wpm,fillers:f,words:n,uniq:u,vocal:v,date:Date.now()}}
function tips(a){const t=[];a.wpm<100?t.push(`Your pace is slow (${a.wpm} WPM). Aim for 120–150 WPM.`):a.wpm>170?t.push(`You speak fast (${a.wpm} WPM). Slow down so each word is clear.`):t.push(`Your pace (${a.wpm} WPM) is in a great range. Keep it up!`);
if(a.fillers>2)t.push(`Reduce fillers like “um” and “uh” (${a.fillers} found). Pause silently instead.`);
if(a.vocal.pausePct>30)t.push(`About ${a.vocal.pausePct}% of your time was silence. Plan 2–3 key points before you start.`);
if(a.vocabulary<85)t.push("Try more advanced vocabulary: swap “good” for “beneficial” and “big” for “significant”.");
if(a.vocal.variation<25)t.push("Your volume is flat. Stress key words to sound more confident.");
t.push("Structure answers with PREP: Point, Reason, Example, Point.");return t}
function ins(a){const s=[],w=[];a.intonation>=85?s.push("Natural intonation"):w.push("Practise more expressive intonation");a.fluency>=85&&a.fillers<=2?s.push("Fluent speaking pace"):w.push("Reduce filler words");a.grammar>=85?s.push("Grammar akurat"):w.push("Improve sentence accuracy");a.vocabulary>=85?s.push("Kosakata kaya"):w.push("Use more advanced vocabulary");return{s,w}}
const EVT={intonation:["Expressive, natural pitch and rhythm.","Fairly natural, but a little flat in places.","Flat or uneven delivery. Vary your pitch and stress."],fluency:["Smooth and steady delivery.","Good flow, with some pauses or fillers.","Frequent pauses and fillers broke your flow."],grammar:["Accurate sentences with good structure.","Generally correct, with some sentence issues.","Frequent errors or very short sentences."],vocabulary:["Rich and varied word choice.","Adequate range. Try more precise words.","Limited range with repeated words."]};
const EVS={intonation:"Stress key words and let your pitch rise and fall naturally.",fluency:"Pause silently instead of saying “um”. Aim for 120–150 WPM.",grammar:"Mix short and longer sentences and check your tenses.",vocabulary:"Swap “good” and “big” for “beneficial” and “significant”."};
const sc=v=>v<=10?v*10:v;
