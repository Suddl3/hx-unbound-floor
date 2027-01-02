// The search box: every word must be in a section; a word in its heading counts more. IDX (search.js) and ROOT are set before this.
const q=document.getElementById('q'),r=document.getElementById('r'),d=document.querySelector('details');
if(innerWidth<=800)d.open=false;
q.oninput=()=>{const w=q.value.toLowerCase().split(/\s+/).filter(Boolean);r.textContent='';
if(!w.length)return;
const h=IDX.map(e=>{const t=e.h.toLowerCase(),b=e.b.toLowerCase();let s=0;
for(const x of w){if(t.includes(x))s+=5;else if(b.includes(x))s+=1;else return null}return[s,e]}).filter(Boolean).sort((a,b)=>b[0]-a[0]).slice(0,12);
if(!h.length){r.textContent='Nothing found.';return}for(const[,e]of h){const a=document.createElement('a');a.href=ROOT+e.u;a.textContent=e.h;
const s=document.createElement('small');s.textContent=e.p;a.append(s);r.append(a)}}
