const $=id=>document.getElementById(id);const rnd=n=>Math.floor(Math.random()*n);
const esc=s=>String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
function ask(q,cb){const o=q.options.map((x,i)=>({x,i})).sort(()=>Math.random()-.5);
 $('stage').innerHTML=`<div class="card"><h3>${esc(q.prompt)}</h3>${o.map(a=>`<button class="sec" style="display:block;width:100%;margin:6px 0" data-i="${a.i}">${esc(a.x)}</button>`).join('')}<p id="fb" role="status"></p></div>`;
 [...document.querySelectorAll('[data-i]')].forEach(b=>b.onclick=()=>{const ok=+b.dataset.i===q.answer;document.querySelectorAll('[data-i]').forEach(x=>x.disabled=true);
  $('fb').innerHTML=(ok?'✔ נכון! ':'✘ לא בדיוק. ')+esc(q.feedback)+'<br><button id="nx">המשך</button>';$('nx').onclick=()=>cb(ok)})}
const R={};
R.board=s=>{let pos=0,stars=0,qi=0;const n=s.tiles.length;
 function path(){const w=600,h=140;let pts=s.tiles.map((t,i)=>[40+i*(w-80)/(n-1),70+Math.sin(i*1.2)*45]);
  return `<svg viewBox="0 0 600 140" style="width:100%"><polyline points="${pts.map(p=>p.join(',')).join(' ')}" fill="none" stroke="#6b2d8f" stroke-width="4" stroke-dasharray="8 6"/>`+
  pts.map((p,i)=>`<circle cx="${p[0]}" cy="${p[1]}" r="15" fill="${{start:'#9be7a0',finish:'#ffd34d',challenge:'#e3d4f5',event:'#ffd9b0',bonus:'#fff3a8'}[s.tiles[i].type]}" stroke="#6b2d8f" stroke-width="2"/><text x="${p[0]}" y="${p[1]+4}" font-size="11" text-anchor="middle">${i}</text>`).join('')+
  `<text x="${pts[pos][0]}" y="${pts[pos][1]-20}" font-size="24" text-anchor="middle">🚩</text></svg>`}
 function draw(msg=''){$('stage').innerHTML=`<div class="card">${path()}<p dir="rtl" style="text-align:center"><b>כוכבים:</b> ${stars} ⭐ &nbsp;·&nbsp; <b>תחנה:</b> ${pos} מתוך ${n-1}</p><p dir="rtl">${msg}</p><button id="roll">🎲 זרקו קובייה</button></div>`;$('roll').onclick=roll}
 function land(){const t=s.tiles[pos].type;
  if(pos>=n-1)return end();
  if(t==='challenge')return ask(s.questions[qi++%s.questions.length],ok=>{if(ok)stars++;draw(ok?'כוכב!':'נסו שוב בתור הבא')});
  if(t==='event'||t==='bonus'){const e=s.events[rnd(s.events.length)];stars+=e.stars||0;pos=Math.max(0,Math.min(n-1,pos+(e.move||0)));return draw('אירוע: '+esc(e.text))}
  draw()}
 function roll(){const d=1+rnd(6);pos=Math.min(n-1,pos+d);if(pos>=n-1&&stars<3){pos=n-2;return draw(`יצאתם ${d} אבל צריך 3 כוכבים כדי לסיים`)}land()}
 function end(){$('stage').innerHTML=`<div class="card"><h2>🏁 סיימתם!</h2><p dir="rtl"><b>כוכבים:</b> ${stars} ⭐ · ${esc(s.win)}</p><button onclick="location.reload()">שחקו שוב</button></div>`}
 draw('לחצו כדי להתחיל')};
R.escape=s=>{const got={};let hints=0;
 const steps=()=>`<div class="steps"><b>איך יוצאים מהחדר?</b><ol>
  <li>הקישו על אחד החפצים בחדר</li>
  <li>ענו נכון על החידה שלו וקבלו ספרה</li>
  <li>אספו את כל ${s.objects.length} הספרות</li>
  <li>הזינו את הקוד בדלת, לפי סדר החפצים מימין לשמאל, וצאו!</li></ol></div>`;
 function draw(msg='בחרו חפץ כדי להתחיל'){$('stage').innerHTML=`<div class="card tape tape-p">${steps()}
  <div class="roomrow">${s.objects.map(o=>{const done=got[o.id]!=null;
   return `<button class="obj${done?' done':''}" data-o="${o.id}" ${done?'disabled':''}><span class="oi">${o.icon}</span><span class="on">${esc(o.name)}</span>${done?`<span class="od">${got[o.id]}</span>`:'<span class="od q">?</span>'}</button>`}).join('')}</div>
  <p class="note" dir="rtl" style="text-align:center;margin-bottom:2px">הספרות שאספתם, לפי סדר החפצים מימין לשמאל</p>
  <p class="digrow" dir="rtl">${s.objects.map(o=>`<b class="dig">${got[o.id]??'?'}</b>`).join('')}</p>
  <p class="note" style="text-align:center">${msg}</p>
  <div class="doorbox" dir="rtl"><span style="font-size:36px">🚪</span><span><b>הדלת:</b> הזינו את 4 הספרות שאספתם<br><input id="cd" maxlength="4" inputmode="numeric" placeholder="קוד בן 4 ספרות" style="width:180px;display:inline-block;margin:4px 0"> <button id="op" style="padding:9px 18px;font-size:16px">פתיחת הדלת</button></span></div></div>`;
  document.querySelectorAll('[data-o]').forEach(e=>e.onclick=()=>obj(s.objects[+e.dataset.o]));
  $('op').onclick=()=>{if($('cd').value===s.code)$('stage').innerHTML=`<div class="card"><h2>🎉 הדלת נפתחה!</h2><p>${esc(s.win)}</p><p class="note">רמזים שהשתמשתם בהם: ${hints}</p><button onclick="location.reload()">שחקו שוב</button></div>`;else draw('הקוד שגוי. בדקו את הספרות ואת הסדר')}}
 function obj(o){if(got[o.id]!=null)return draw('כבר פתרתם את '+o.name);ask(o.puzzle,ok=>{if(ok)got[o.id]=o.digit;draw(ok?`כל הכבוד! הספרה של ${o.name} היא ${o.digit}`:'לא נפתר. רמז: '+o.hint),hints+=ok?0:1})}
 draw()};
R.auction=s=>{let i=0,budget=s.budget;const won=[],rv=Array(s.rivals).fill(s.budget);
 function draw(msg=''){if(i>=s.assets.length)return end();const a=s.assets[i];$('stage').innerHTML=`<div class="card"><p>תקציב: ${budget}</p><h3>${esc(a.name)}</h3><p>${esc(a.desc)}<br><small>${esc(a.hint)}</small></p><p>${msg}</p><input id="bd" type="number" min="0" max="${budget}" value="0"><button id="bid">הצעה</button></div>`;
  $('bid').onclick=()=>{const b=Math.min(budget,Math.max(0,+$('bd').value||0));const rb=rv.map(r=>Math.min(r,Math.round(a.value*(.5+Math.random()*.7))));const m=Math.max(...rb);
   if(b>m&&b>0){budget-=b;won.push({a,b});msg=`זכיתם ב${a.name} ב-${b}`}else{const w=rb.indexOf(m);rv[w]-=m;msg=`יריב ${w+1} זכה ב-${m}`}i++;draw(msg)}}
 function end(){const my=won.reduce((x,w)=>x+w.a.value,0)+budget*0;$('stage').innerHTML=`<div class="card"><h2>סיום המכירה</h2><p dir="rtl"><b>זכיתם:</b> ${won.map(w=>esc(w.a.name)+' בשווי '+w.a.value).join(', ')||'כלום'}</p><p dir="rtl"><b>ערך כולל:</b> ${my} · <b>נשאר תקציב:</b> ${budget}</p><button onclick="location.reload()">שחקו שוב</button></div>`}
 draw('הציעו הצעה על הרעיון הראשון')};
R.mystery=s=>{const c=s.case,seen=new Set();
 function draw(){const ex=new Set();seen.forEach(k=>c.evidence[k].excludes.forEach(e=>ex.add(e)));
  $('stage').innerHTML=`<div class="card"><p>${esc(c.brief)}</p>${c.evidence.map((e,k)=>seen.has(k)?`<div class="card"><b>${esc(e.title)}</b><br>${esc(e.text)}</div>`:`<button data-e="${k}">פתחו ${esc(e.title)}</button> `).join('')}
  <h3>חשודים</h3><p>${c.suspects.map((x,k)=>`<span style="${ex.has(k)?'text-decoration:line-through;opacity:.5':''}">${esc(x)}</span>`).join(' | ')}</p><button id="acc" class="sec">הכרעה</button></div>`;
  document.querySelectorAll('[data-e]').forEach(b=>b.onclick=()=>{seen.add(+b.dataset.e);draw()});$('acc').onclick=accuse}
 function accuse(){$('stage').innerHTML=`<div class="card"><h3>מי אשם?</h3>${c.suspects.map((x,k)=>`<label><input type="radio" name="s" value="${k}" style="width:auto"> ${esc(x)}</label><br>`).join('')}<h3>נימוק</h3>${s.reasons.map((x,k)=>`<label><input type="radio" name="r" value="${k}" style="width:auto"> ${esc(x)}</label><br>`).join('')}<button id="go">שלחו</button></div>`;
  $('go').onclick=()=>{const a=document.querySelector('[name=s]:checked'),r=document.querySelector('[name=r]:checked');if(!a||!r)return;const ok=+a.value===c.culprit,rr=+r.value===s.right_reason;
   $('stage').innerHTML=`<div class="card"><h2>${ok&&rr?'פתרתם!':ok?'החשוד נכון, הנימוק לא':'לא מדויק'}</h2><button onclick="location.reload()">שחקו שוב</button></div>`}}
 draw()};
R.challenge=s=>{let sel=null,done=0;const items=s.sort.items;
 function draw(msg=''){$('stage').innerHTML=`<div class="card"><h3>מיון</h3><p>${msg}</p><p>${items.map((x,k)=>x.ok?'':`<button class="sec" data-k="${k}" style="${sel===k?'background:#f28c1b':''}">${esc(x.text)}</button> `).join('')}</p><p>${s.sort.groups.map((g,k)=>`<button data-g="${k}" style="margin:4px">${esc(g)}</button>`).join('')}</p></div>`;
  document.querySelectorAll('[data-k]').forEach(b=>b.onclick=()=>{sel=+b.dataset.k;draw()});
  document.querySelectorAll('[data-g]').forEach(b=>b.onclick=()=>{if(sel==null)return draw('בחרו קודם מושג');if(items[sel].group===+b.dataset.g){items[sel].ok=1;done++;sel=null;if(done===items.length)return seq();draw('נכון!')}else draw('לא מתאים, נסו שוב')})}
 function seq(){const st=s.sequence.steps,order=[];const sh=st.map((x,i)=>({x,i})).sort(()=>Math.random()-.5);
  function d(){$('stage').innerHTML=`<div class="card"><h3>${esc(s.sequence.prompt)}</h3><p>הסדר שלכם: ${order.map(i=>esc(st[i])).join(' ← ')}</p>${sh.filter(a=>!order.includes(a.i)).map(a=>`<button class="sec" data-i="${a.i}" style="display:block;margin:5px 0">${esc(a.x)}</button>`).join('')}</div>`;
   document.querySelectorAll('[data-i]').forEach(b=>b.onclick=()=>{const i=+b.dataset.i;if(i===order.length){order.push(i);if(order.length===st.length)$('stage').innerHTML='<div class="card"><h2>🎉 השלמתם!</h2><button onclick="location.reload()">שחקו שוב</button></div>';else d()}else{alert('לא בסדר הנכון, נסו שוב')}})}
  d()}
 draw()};
R.memory=s=>{const pairs=s.pairs;let opened=[],lock=false,found=0,moves=0;
 const cards=[];pairs.forEach((p,i)=>{cards.push({t:p.term,k:i});cards.push({t:p.match,k:i})});
 cards.sort(()=>Math.random()-.5);
 const steps=()=>`<div class="steps"><b>איך משחקים?</b><ol><li>הקישו על קלף כדי להפוך אותו</li><li>הקישו על קלף נוסף ומצאו את הזוג: מושג וההגדרה שלו</li><li>זוג נכון נשמר גלוי; זוג שגוי מתהפך חזרה</li><li>מצאו את כל ${pairs.length} הזוגות</li></ol></div>`;
 function draw(){$('stage').innerHTML=`<div class="card tape tape-p">${steps()}<p dir="rtl" style="text-align:center"><b>זוגות שנמצאו:</b> ${found} מתוך ${pairs.length} &nbsp;·&nbsp; <b>מהלכים:</b> ${moves}</p><div class="memgrid">${cards.map((c,i)=>`<button class="memcard${c.up?' up':''}${c.done?' done':''}" data-c="${i}">${c.up||c.done?esc(c.t):'?'}</button>`).join('')}</div></div>`;
  document.querySelectorAll('[data-c]').forEach(b=>b.onclick=()=>flip(+b.dataset.c))}
 function flip(i){if(lock)return;const c=cards[i];if(c.up||c.done)return;
  c.up=true;opened.push(i);if(opened.length===2)moves++;draw();
  if(opened.length===2){const a=opened[0],b=opened[1];opened=[];lock=true;
   if(cards[a].k===cards[b].k){setTimeout(()=>{cards[a].done=cards[b].done=true;lock=false;found++;if(found===pairs.length)win();else draw()},650)}
   else setTimeout(()=>{cards[a].up=cards[b].up=false;lock=false;draw()},1400)}}
 function win(){$('stage').innerHTML=`<div class="card"><h2>🎉 כל הזוגות נמצאו!</h2><p dir="rtl">${esc(s.win)}</p><p class="note">מהלכים: ${moves}</p><button onclick="location.reload()">שחקו שוב</button></div>`}
 draw()};
(async()=>{const t=location.pathname.split('/').pop();const r=await fetch('/api/play/'+t);
 if(!r.ok){$('g').textContent='המשחק לא נמצא או שלא פורסם';return}
 const j=await r.json(),s=j.spec;$('g').innerHTML=`<h1>${esc(s.title)}</h1><p>${esc(s.story)}</p><p><b>מטרה:</b> ${esc(s.goal)}</p><p><b>ניצחון:</b> ${esc(s.win)}</p>`;
 $('rules').innerHTML='<ul>'+s.rules.map(x=>`<li>${esc(x)}</li>`).join('')+'</ul>';R[j.category](s)})();

document.getElementById('grp').onclick=async()=>{const t=location.pathname.split('/').pop();const r=await fetch('/api/room/new/'+t,{method:'POST'});const j=await r.json();
 if(!r.ok){$('grpmsg').textContent=j.message;return}
 sessionStorage.setItem('host_'+j.code,j.host);location='/room/'+j.code+'?host='+j.host+'&screen=1'};

$('fbsend').onclick=async()=>{const t=$('fbtext').value.trim();
 if(t.length<3){$('fbmsg').textContent='כתבו כמה מילים';return}
 const tok=location.pathname.split('/').pop();
 const r=await fetch('/api/feedback',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:t,share_token:tok})});
 const j=await r.json();
 if(r.ok){$('fbtext').value='';$('fbmsg').textContent='תודה! המשוב נשלח 💜'}
 else $('fbmsg').textContent=j.message||'לא נשלח. נסו שוב'};
