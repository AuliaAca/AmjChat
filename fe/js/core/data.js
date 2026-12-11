// Shared state, storage helpers and sample data
const V={}; // page renderers: each file in pages/ adds V.<page>
const B="AMJChat";
const T={General:[["Someone Who Inspires You","Describe a person who influenced your life and explain how."],["A Challenge You Overcame","Talk about a difficult moment and what you learned."],["Your Plans for the Future","Where do you see yourself in five years, and why?"]],Education:[["The Importance of Technology in Education","What do you think about the role of technology in modern education?"],["Should Students Wear Uniforms?","Give your opinion with reasons and examples."],["Learning Online vs. In Class","Which do you prefer and why?"]],Technology:[["Is Social Media Good for Society?","Discuss the benefits and risks of social media."],["The Future of Artificial Intelligence","How will AI change the way we work and study?"],["A Gadget You Can’t Live Without","Explain what it is and how it helps you."]],Environment:[["Protecting the Environment","What can individuals do to reduce pollution and waste?"],["Climate Change and Daily Life","How does a changing climate affect people around you?"],["Cities vs. Nature","Is it better to live in a busy city or near nature?"]],"Daily Life":[["Your Perfect Weekend","Describe how you would spend an ideal weekend."],["A Habit You Want to Build","What is it, and how will you make it stick?"],["Your Favourite Place to Relax","Describe the place and why it matters to you."]]};
const rd=(k,d)=>{try{return JSON.parse(localStorage.getItem(k))??d}catch{return d}};
const wr=(k,v)=>{try{localStorage.setItem(k,JSON.stringify(v))}catch{}};
const seed=()=>[62,70,78,85].map((o,i)=>({overall:o,intonation:o+4,fluency:o-2,grammar:o+1,vocabulary:o-5,wpm:118+i*4,fillers:5-i,words:90+i*10,uniq:60+i*6,vocal:{avgVolume:40,variation:38,pausePct:24-i*3},topic:T.General[i%3][0],transcript:"",date:Date.now()-(3-i)*6048e5}));
const S={page:rd("amj_u",null)?"dashboard":"landing",user:rd("amj_u",null),hist:(rd("amj_h",null)||seed()).map(h=>({...h,intonation:h.intonation??h.pronunciation})),cat:"Education",topic:null,last:null,open:false,tab:"Analysis Overview",ctab:"Key Insights",lt:"login",err:"",range:"4"};
const rt=(c,p)=>{const l=T[c].filter(x=>x[0]!==p);return l[Math.floor(Math.random()*l.length)]};
const ini=n=>n.split(" ").map(p=>p[0]).join("").slice(0,2).toUpperCase()||"U";
const cl=v=>Math.max(0,Math.min(100,Math.round(v)));
const avg=()=>Math.round(S.hist.reduce((a,h)=>a+h.overall,0)/(S.hist.length||1));
const imp=d=>d.length>1?Math.round((d[d.length-1]-d[0])/(d[0]||1)*100):0;
const cur=()=>S.last||S.hist[S.hist.length-1];
const avgOf=k=>Math.round(S.hist.reduce((a,h)=>a+h[k],0)/(S.hist.length||1));
const catAvg=()=>["intonation","fluency","grammar","vocabulary"].map(k=>[k,Math.round(S.hist.reduce((a,h)=>a+h[k],0)/(S.hist.length||1))]).sort((a,b)=>b[1]-a[1]);
