// Strona Zestawienie
(function(){
var box=document.getElementById('coupon');
function el(tag,txt,cls){var e=document.createElement(tag);if(txt!==undefined)e.textContent=txt;if(cls)e.className=cls;return e;}
function query(c){var q=new URLSearchParams();c.forEach(function(l){q.append('leg',l.id);q.append('odds',l.odds||'');});return q;}
function num(x){var v=parseFloat(String(x).replace(',','.'));return isFinite(v)?v:null;}
function ako(d,inps,panel){
  panel.textContent='';
  var n=0,pAll=1,oAll=1,miss=0,fromDb=0,seen={},same=false;
  d.legs.forEach(function(l,i){
    if(l.blad)return;n++;pAll*=l.p;var k=(l.data||'')+(l.mecz||'');if(seen[k])same=true;seen[k]=1;
    var v=inps[i]?num(inps[i].value):null;
    if(v&&v>1){oAll*=v;}else if(l.kurs_uzyty&&l.kurs_uzyty>1){oAll*=l.kurs_uzyty;fromDb++;}else{miss++;}
  });
  if(!n){return;}
  panel.appendChild(el('div','AKO z '+n+' typ'+(n===1?'u':n<5?'ów':'ów')+' (kursy się mnożą)','t'));
  var rows=[];
  if(!same){rows.push(['Szansa wszystkich typów wg modelu',(100*pAll).toFixed(1)+'%']);rows.push(['Uczciwy kurs AKO (z prognoz modelu)',(1/pAll).toFixed(2)]);}
  else rows.push(['Uwaga','są typy z tego samego meczu - nie są niezależne, szansy łącznej nie liczę']);
  if(miss===0){
    rows.push(['Kurs AKO (iloczyn kursów)'+(fromDb?' - w tym '+fromDb+' z bazy':''),oAll.toFixed(2)]);
    if(!same){var ev=pAll*oAll-1;rows.push(['Wartość oczekiwana (model)',(ev>=0?'+':'')+(100*ev).toFixed(0)+'% stawki']);}
  }else{
    if(miss<n)rows.push(['Iloczyn znanych kursów (bez '+miss+' brakujących)',oAll.toFixed(2)]);
    rows.push(['Brak kursu','wpisz kurs przy '+miss+' typ'+(miss===1?'ie':'ach')+', a policzę pełne AKO']);
  }
  var tb=el('table');tb.className='wrap';rows.forEach(function(r){var tr=el('tr');tr.appendChild(el('td',r[0]));tr.appendChild(el('td',r[1]));tb.appendChild(tr);});panel.appendChild(tb);
  if(miss===0&&!same){var nt=el('div','Wartość oczekiwana zakłada, że model ma rację - to wersja optymistyczna. Im więcej typów, tym bardziej marża bukmachera i błąd modelu się kumulują.','small');nt.style.marginTop='6px';panel.appendChild(nt);}
  var line=el('div',undefined,'m');line.style.marginTop='8px';line.appendChild(document.createTextNode('Stawka: '));
  var st=el('input');st.type='number';st.step='1';st.style.width='80px';
  try{st.value=localStorage.getItem('fb_stake')||'10';}catch(e){st.value='10';}
  var res=el('span');line.appendChild(st);line.appendChild(document.createTextNode(' zł  '));line.appendChild(res);panel.appendChild(line);
  function upd(){var x=num(st.value)||0;try{localStorage.setItem('fb_stake',st.value);}catch(e){}
    res.textContent=miss===0?('→ wygrana '+(x*oAll).toFixed(2)+' zł (zysk '+(x*oAll-x).toFixed(2)+' zł)'+(same?'':', średnio wg modelu '+(x*(pAll*oAll-1)>=0?'+':'')+(x*(pAll*oAll-1)).toFixed(2)+' zł')):'';}
  st.addEventListener('input',upd);upd();
  if(miss===0){
    var sv=el('button','Zapisz w dzienniku zakładów');sv.style.marginLeft='10px';var msg=el('span','','m');
    sv.addEventListener('click',function(){
      var ids=[],od=[];d.legs.forEach(function(l,i){if(l.blad)return;ids.push(l.id);var v=inps[i]?num(inps[i].value):null;od.push(v&&v>1?String(v):'');});
      fetch('/api/bets',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({legs:ids,odds:od,stake:st.value})})
        .then(function(r){return r.json();}).then(function(x){
          if(x.ok){msg.textContent=' ✓ zapisano (kurs '+x.kurs.toFixed(2)+') - zobacz zakładkę Moje zakłady';sv.disabled=true;}else{msg.textContent=' '+(x.blad||'błąd zapisu');}
        }).catch(function(){msg.textContent=' błąd połączenia';});});
    line.appendChild(sv);line.appendChild(msg);
  }
}
function pdfHref(c){var pt=document.getElementById('pdftop');if(!pt)return;var qq=query(c);try{qq.append('stake',localStorage.getItem('fb_stake')||'');}catch(e){}
  pt.href='/export/coupon.pdf?'+qq.toString();pt.style.display=c.length?'inline-flex':'none';}
document.addEventListener('click',function(e){var t=e.target.closest&&e.target.closest('#pdftop');if(t)pdfHref(fbLoad());});
function draw(){
  var c=fbLoad();
  pdfHref(c);
  if(!c.length){box.textContent='Zestawienie jest puste. Dodaj typy ze strony Podpowiedzi albo Mecz (przycisk ＋).';return;}
  fetch('/api/coupon?'+query(c).toString()).then(function(r){return r.json().then(function(d){return [r.status,d];});}).then(function(x){
    if(x[0]===202){box.textContent=x[1].komunikat;setTimeout(draw,6000);return;}
    render(x[1],c);
  }).catch(function(){box.textContent='Nie udało się pobrać danych zestawienia.';});
}
function render(d,c){
  box.textContent='';
  var t=el('table');var h=el('tr');['mecz','rynek','szansa','fair','Twój kurs',''].forEach(function(x){h.appendChild(el('th',x));});t.appendChild(h);
  var inps=[];
  d.legs.forEach(function(l,i){
    var r=el('tr');
    r.appendChild(el('td',(l.data||'').slice(5)+(l.godz?' '+l.godz:'')+' '+(l.mecz||l.id)));
    if(l.blad){var td=el('td',l.blad,'warn');td.colSpan=3;r.appendChild(td);}
    else{r.appendChild(el('td',l.rynek));r.appendChild(el('td',(100*l.p).toFixed(0)+'%'));r.appendChild(el('td',l.kurs_fair.toFixed(2)));}
    var tdo=el('td');
    if(!l.blad){var inp=el('input');inp.type='number';inp.step='0.01';inp.style.width='70px';inp.placeholder=l.kurs_uzyty&&l.kurs_zrodlo!=='Twój'?String(l.kurs_uzyty):'kurs';
      inp.value=c[i].odds||'';inps[i]=inp;
      inp.addEventListener('input',function(){var cc=fbLoad();cc[i].odds=inp.value;fbSave(cc);ako(d,inps,panel);});
      inp.addEventListener('change',function(){draw();});tdo.appendChild(inp);}
    r.appendChild(tdo);
    var tdx=el('td');var b=el('button','✕');b.setAttribute('aria-label','Usuń typ');b.addEventListener('click',function(){var cc=fbLoad();cc.splice(i,1);fbSave(cc);draw();});tdx.appendChild(b);r.appendChild(tdx);
    t.appendChild(r);
    (l.ostrzezenia||[]).forEach(function(w){var rw=el('tr');var tw=el('td','⚠ '+w,'warn');tw.colSpan=6;tw.style.fontSize='13px';tw.style.textAlign='left';rw.appendChild(tw);t.appendChild(rw);});
  });
  t.className='stack';box.appendChild(t);fbLabels();
  var panel=el('div',undefined,'card');panel.style.marginTop='10px';box.appendChild(panel);ako(d,inps,panel);
  var s=el('div',d.podsumowanie,'m');s.style.whiteSpace='pre-wrap';s.style.marginTop='10px';box.appendChild(s);
  var pdf=el('a','Pobierz PDF');pdf.className='btn';pdf.style.marginTop='10px';pdf.style.marginRight='8px';pdf.style.textDecoration='none';
  var qp=query(c);try{qp.append('stake',localStorage.getItem('fb_stake')||'');}catch(e){}pdf.href='/export/coupon.pdf?'+qp.toString();pdf.target='_blank';box.appendChild(pdf);
  var tp=el('button','Zapisz jako kupon w Moich typach');tp.className='add';tp.style.marginTop='10px';tp.style.marginRight='8px';
  var tpm=el('div','','m');
  tp.addEventListener('click',function(){var cc=fbLoad();if(!cc.length)return;tp.disabled=true;tpm.textContent='Zapisuję…';
    fetch('/api/picks/from-coupon',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({legs:cc.map(function(l){return l.id;}),odds:cc.map(function(l){return l.odds||'';})})})
      .then(function(r){return r.json().catch(function(){return {ok:false,blad:'błąd serwera (HTTP '+r.status+')'};});})
      .then(function(x){if(x.ok){var k=parseInt(x.kupon,10);tpm.textContent='✓ Zapisano jako ';var a=el('a','kupon nr '+k);a.href='/picks#kupon'+k;tpm.appendChild(a);
          tpm.appendChild(document.createTextNode(' ('+x.n+' typ(ów))'+(x.pominiete.length?'. Pominięto: '+x.pominiete.join('; '):'')));}
        else{tp.disabled=false;tpm.textContent=x.blad||'Nie udało się zapisać';}})
      .catch(function(){tp.disabled=false;tpm.textContent='Brak połączenia - kupon nie został zapisany';});});
  box.appendChild(tp);
  var clr=el('button','Wyczyść zestawienie');clr.addEventListener('click',function(){fbSave([]);draw();});clr.style.marginTop='10px';box.appendChild(clr);box.appendChild(tpm);
}
var ai=document.getElementById('aibtn');
if(ai)ai.addEventListener('click',function(){
  var code=localStorage.getItem('fb_ai_code')||prompt('Kod dostępu do analizy AI (AI_ACCESS_CODE):');if(!code)return;
  var c=fbLoad(),out=document.getElementById('aiout');out.textContent='Analizuję… (może potrwać do minuty)';
  fetch('/api/ai/coupon',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Code':code},
    body:JSON.stringify({legs:c.map(function(l){return l.id;}),odds:c.map(function(l){return l.odds||'';})})})
  .then(function(r){return r.json().then(function(d){return [r.status,d];});}).then(function(x){
    if(x[0]===403){localStorage.removeItem('fb_ai_code');out.textContent=x[1].error;return;}
    if(x[1].error){out.textContent=x[1].error;return;}
    localStorage.setItem('fb_ai_code',code);out.textContent=x[1].tekst+(x[1].zrodla&&x[1].zrodla.length?'\n\nŹródła:\n'+x[1].zrodla.map(function(s){return '• '+s.tytul+' - '+s.url;}).join('\n'):'')+(x[1].z_cache?'\n\n(wynik z pamięci podręcznej)':'');
  }).catch(function(){out.textContent='Błąd połączenia.';});
});
draw();
})();
