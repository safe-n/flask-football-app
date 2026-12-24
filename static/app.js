// Wspólny kod stron: zestawienie w pamięci przeglądarki, kafelki „Moje typy”, menu.
var FB_KEY='fb_coupon';
function fbLoad(){try{return JSON.parse(localStorage.getItem(FB_KEY))||[];}catch(e){return [];}}
function fbSave(c){try{localStorage.setItem(FB_KEY,JSON.stringify(c));}catch(e){}fbBadge();}
function fbHas(id){return fbLoad().some(function(l){return l.id===id;});}
function fbAdd(id){var c=fbLoad();if(!c.some(function(l){return l.id===id;})){c.push({id:id,odds:''});fbSave(c);return true;}return false;}
function fbRemove(id){var c=fbLoad().filter(function(l){return l.id!==id;});fbSave(c);}
function fbBadge(){var n=fbLoad().length,b=document.getElementById('fb-badge');if(b)b.textContent=n?String(n):'';}
function fbIds(t){return t.getAttribute('data-ids')?JSON.parse(t.getAttribute('data-ids')):[t.getAttribute('data-id')];}
function fbSync(){document.querySelectorAll('.add[data-id],.add[data-ids]').forEach(function(t){
  if(!t.hasAttribute('data-label'))t.setAttribute('data-label',t.textContent);
  var on=fbIds(t).every(fbHas);t.classList.toggle('on',on);
  t.textContent=on?(t.hasAttribute('data-ids')?'✓ w zestawieniu - kliknij, by odznaczyć':'✓'):t.getAttribute('data-label');
  t.title=on?'Kliknij, aby usunąć z zestawienia':'Kliknij, aby dodać ten typ';});}
document.addEventListener('click',function(e){var t=e.target.closest&&e.target.closest('.add[data-id],.add[data-ids]');if(!t)return;
  var ids=fbIds(t);
  if(ids.every(fbHas))ids.forEach(fbRemove);else ids.forEach(fbAdd);
  fbSync();});
function pkToggle(t){if(t.classList.contains('busy'))return;t.classList.add('busy');
  fetch('/api/picks',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({leg:t.getAttribute('data-pick')})})
  .then(function(r){return r.json().catch(function(){return {ok:false,blad:'Błąd serwera (HTTP '+r.status+') - typ nie został zapisany. Spróbuj ponownie za chwilę.'};});})
  .then(function(j){t.classList.remove('busy');if(!j.ok){alert(j.blad||'Nie udało się zapisać typu');return;}
    t.classList.toggle('on',j.on);t.title=j.on?'Zapisany w Moich typach - kliknij, aby usunąć':'Kliknij, aby dodać do Moich typów';})
  .catch(function(){t.classList.remove('busy');alert('Brak połączenia - typ nie został zapisany');});}
document.addEventListener('click',function(e){var t=e.target.closest&&e.target.closest('.b.pk[data-pick]');if(t)pkToggle(t);});
document.addEventListener('keydown',function(e){var t=e.target.closest&&e.target.closest('.b.pk[data-pick]');if(t&&(e.key==='Enter'||e.key===' ')){e.preventDefault();pkToggle(t);}});
// tabela .stack na telefonie: każdy wiersz staje się kartą, a komórki dostają podpis z nagłówka
function fbLabels(){document.querySelectorAll('table.stack').forEach(function(t){var h=[].map.call(t.rows[0].cells,function(c){return c.textContent;});
  [].slice.call(t.rows,1).forEach(function(r){if(r.cells.length>1)[].forEach.call(r.cells,function(c,i){if(i&&h[i]&&c.colSpan===1)c.setAttribute('data-l',h[i]);});});});}
document.addEventListener('DOMContentLoaded',function(){fbBadge();fbSync();fbLabels();});
window.addEventListener('pageshow',function(){fbBadge();fbSync();});

// ---- menu „Więcej”, wybór ligi, dni i formularze (0.11.0) - bez skryptów w atrybutach HTML
function fbMore(open){var b=document.getElementById('more-btn');if(!b)return;
  document.body.classList.toggle('more-open',open);b.setAttribute('aria-expanded',open?'true':'false');}
document.addEventListener('click',function(e){var c=e.target.closest;if(!c)return;
  if(e.target.closest('#more-btn')){fbMore(!document.body.classList.contains('more-open'));return;}
  if(!e.target.closest('#more'))fbMore(false);
  if(e.target.closest('[data-print]')){e.preventDefault();window.print();return;}
  var d=e.target.closest('[data-show-day]');
  if(d){fbDay=d.getAttribute('data-show-day');
    document.querySelectorAll('[data-show-day]').forEach(function(x){x.setAttribute('aria-pressed',x===d?'true':'false');});fbDays();}
  var r=e.target.closest('[data-retry]');if(r)fbLeague(r.closest('.lig'));
});
document.addEventListener('keydown',function(e){if(e.key==='Escape'){if(document.body.classList.contains('more-open')){fbMore(false);document.getElementById('more-btn').focus();}}});
document.addEventListener('change',function(e){if(e.target.hasAttribute&&e.target.hasAttribute('data-autosubmit'))e.target.form.submit();});
document.addEventListener('submit',function(e){var q=e.target.getAttribute('data-confirm');if(q&&!confirm(q))e.preventDefault();});
// ---- dni i „Wszystkie ligi”: paski lig wczytują się po kolei (model każdej ligi liczy serwer), zwinięte dopiero po rozwinięciu
var fbDay='';
function fbDays(){document.querySelectorAll('.days').forEach(function(box){var n=0,all=box.querySelectorAll('section[data-day]');
  all.forEach(function(s){s.hidden=!!fbDay&&s.getAttribute('data-day')!==fbDay;if(!s.hidden)n++;});
  var m=box.querySelector('.noday');if(!m){m=document.createElement('p');m.className='m noday';m.textContent='Tego dnia nie ma meczów w tej lidze.';box.appendChild(m);}
  m.hidden=!all.length||n>0;});}
function fbClosed(){try{return JSON.parse(localStorage.getItem('fb_ligi'))||[];}catch(e){return [];}}
function fbSay(box,t,retry){box.textContent='';var p=document.createElement('p');p.className='m';p.textContent=t;box.appendChild(p);
  if(retry){var b=document.createElement('button');b.type='button';b.setAttribute('data-retry','');b.textContent='Spróbuj ponownie';box.appendChild(b);}}
function fbLeague(d){var box=d.querySelector('.days');d.setAttribute('data-state','busy');fbSay(box,'Liczę prognozy…');
  return fetch('/?part=1&league='+encodeURIComponent(d.getAttribute('data-league'))).then(function(r){
    if(r.status===503){fbSay(box,'Serwer wczytuje dane, ponawiam za chwilę…');return new Promise(function(ok){setTimeout(ok,6000);}).then(function(){return fbLeague(d);});}
    if(!r.ok)throw 0;return r.text().then(function(t){box.innerHTML=t;d.setAttribute('data-state','ok');fbDays();});
  }).catch(function(){d.setAttribute('data-state','err');fbSay(box,'Nie udało się wczytać tej ligi.',true);});}
function fbNext(){if(document.querySelector('.lig[data-state=busy]'))return;var d=document.querySelector('.lig[open]:not([data-state])');if(d)fbLeague(d).then(fbNext);}
document.addEventListener('DOMContentLoaded',function(){
  var cur=document.querySelector('.ligi [aria-current]');if(cur){var n=cur.parentNode;var w=n.querySelector('.every');n.scrollLeft=cur===w?0:cur.offsetLeft-(w?w.offsetWidth:16);}
  var off=fbClosed(),L=document.querySelectorAll('.lig');
  L.forEach(function(d){if(off.indexOf(d.getAttribute('data-league'))>=0)d.open=false;
    d.addEventListener('toggle',function(){var c=fbClosed().filter(function(x){return x!==d.getAttribute('data-league');});
      if(!d.open)c.push(d.getAttribute('data-league'));try{localStorage.setItem('fb_ligi',JSON.stringify(c));}catch(e){}fbNext();});});
  fbNext();});
