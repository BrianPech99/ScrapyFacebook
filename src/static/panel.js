const $ = id => document.getElementById(id);
lucide.createIcons();
document.querySelectorAll('form[data-confirm]').forEach(form => {
  form.addEventListener('submit', event => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
});
document.addEventListener('click', e => {
  if (e.target.closest('#hamburger')) document.body.classList.toggle('open');
  else if (!e.target.closest('aside')) document.body.classList.remove('open');
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') document.body.classList.remove('open');
});
if ($('bars')) {
  const bars = JSON.parse($('bars').dataset.series);
  const ring = JSON.parse($('ring').dataset.series);
  const values = {id:'values', afterDatasetsDraw(chart) {
    const ctx = chart.ctx;
    ctx.save();
    ctx.fillStyle='#334863';
    ctx.font='600 12px Segoe UI, sans-serif';
    chart.getDatasetMeta(0).data.forEach((bar,i)=>ctx.fillText(bars[i][1],bar.x+7,bar.y+4));
    ctx.restore();
  }};
  Chart.defaults.font.family='Segoe UI, sans-serif';
  Chart.defaults.color='#52647d';
  new Chart($('bars'), {type:'bar',plugins:[values],data:{labels:bars.map(r=>r[0].length>20?r[0].slice(0,18)+'…':r[0]),
    datasets:[{data:bars.map(r=>r[1]),backgroundColor:'#4776ed',barThickness:16,borderRadius:5,borderSkipped:false}]},
    options:{indexAxis:'y',maintainAspectRatio:false,layout:{padding:{right:28}},
      scales:{x:{beginAtZero:true,border:{display:false},grid:{color:'#edf1f7'},ticks:{precision:0,maxTicksLimit:6}},
      y:{grid:{display:false},border:{display:false},ticks:{font:{size:12},autoSkip:false}}},
      plugins:{legend:{display:false},tooltip:{callbacks:{title:items=>bars[items[0].dataIndex][0]}}},
      onClick:(_,items)=>{if(items.length)location.href='/invitaciones?categoria='+encodeURIComponent(bars[items[0].index][0]);}}});
  new Chart($('ring'),{type:'doughnut',data:{labels:ring.map(r=>r[0]),datasets:[{data:ring.map(r=>r[1]),
    backgroundColor:['#12b396','#ffb44d','#577bf2','#975ed2','#e46773','#7487aa'],borderWidth:3,borderRadius:4}]},
    options:{cutout:'76%',maintainAspectRatio:false,plugins:{legend:{display:false}},
      onClick:(_,items)=>{if(items.length)location.href='/invitaciones?estado='+encodeURIComponent(ring[items[0].index][0]);}}});
}
const clean = s=>s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
if ($('query')) {
  const params = new URLSearchParams(location.search);
  if (params.has('estado')) $('state').value=params.get('estado');
  if ($('category') && params.has('categoria')) $('category').value=params.get('categoria');
  function filter() {
    let n=0;
    for(const row of document.querySelectorAll('[data-row]')) {
      const searchable = row.dataset.query ? row.querySelector('b').textContent+' '+row.dataset.query : row.textContent;
      row.hidden = !clean(searchable).includes(clean($('query').value)) ||
        ($('state').value && row.dataset.state!==$('state').value) ||
        ($('category')?.value && row.dataset.category!==$('category').value) || false;
      if(!row.hidden)n++;
    }
    $('count').textContent=n+' resultados';
  }
  document.querySelectorAll('.filters input,.filters select').forEach(el=>el.addEventListener('input',filter));
  filter();
}
$('textSearch')?.addEventListener('input', e=>{
  document.querySelectorAll('.post').forEach(row=>row.hidden=!clean(row.textContent).includes(clean(e.target.value)));
});
document.querySelectorAll('[data-copy]').forEach(el=>el.onclick=async()=>{
  try {await navigator.clipboard.writeText(el.dataset.copy);$('notice').textContent='Enlace copiado';}
  catch { $('notice').textContent=el.dataset.copy; }
  $('notice').hidden=false;
  setTimeout(()=>$('notice').hidden=true,3000);
});
if ($('mode')) {
  const mode=$('mode'), form=mode.form;
  const scope=$('scope'), boxes=[...form.querySelectorAll('[name=group_ids]')];
  const manual=$('manualGroups'), limit=form.elements.groups;
  const submit=form.querySelector('button[type=submit]');
  $('groupFilter').oninput=e=>{
    for(const box of boxes) box.parentElement.hidden=!clean(box.parentElement.textContent).includes(clean(e.target.value));
  };
  $('markVisible').onclick=()=>{
    for(const box of boxes) if(!box.parentElement.hidden) box.checked=true;
    update();
  };
  $('clearGroups').onclick=()=>{for(const box of boxes) box.checked=false; update();};
  function update() {
    const single=scope.value==='single';
    manual.hidden=manual.disabled=scope.value!=='manual';
    $('singleGroup').hidden=form.elements.group.disabled=!single;
    form.elements.group.required=single;
    limit.closest('label').hidden=limit.disabled=scope.value!=='limit';
    if(!single && mode.value==='first') mode.value='standard';
    mode.querySelector('[value=first]').disabled=!single;
    const n=boxes.filter(box=>box.checked).length;
    $('picked').textContent=n+' grupos seleccionados';
    const profiles=[...form.querySelectorAll('[name=account]:checked')];
    const due=Number(scope.dataset.due);
    const count=single?1:scope.value==='manual'?n:scope.value==='all'?due:Math.min(due,Math.max(0,Number(limit.value)));
    $('allocation').textContent=profiles.length ?
      count+' grupos en cola · Hasta '+Math.min(count,profiles.length)+' cuentas simultáneas' :
      'Elige al menos una cuenta.';
    $('sampleOption').hidden=form.elements.sample.disabled=mode.value!=='feed';
    submit.disabled=(!manual.hidden && n===0) || !profiles.length;
    form.elements.terms.disabled=mode.value==='feed';
    form.elements.terms.required=mode.value==='custom';
    form.elements.terms.placeholder=mode.value==='custom'?'Ej. grupo de vecinos, noticias':'Opcional · se añaden a las predeterminadas';
  }
  limit.addEventListener('input',update);
  form.addEventListener('change',update);
  update();
}
function showScan(scan) {
  if(!scan || !$('scanStats'))return;
  $('scanStats').hidden=false;
  const pct=Math.floor(100*scan.done/scan.total);
  $('scanBar').style.width=pct+'%';
  $('scanBar').parentElement.setAttribute('aria-valuenow',pct);
  $('scanPercent').textContent=pct+'%';
  $('scanCount').textContent=scan.done+' de '+scan.total+' grupos procesados';
  const workers=Object.entries(scan.workers||{});
  $('scanCurrent').textContent=workers.length ? workers.map(([id,w])=>
    'Cuenta '+id+' · '+w.done+' terminados · '+(w.retries||0)+' reintentos'+(w.group?' · '+w.group+' · '+w.term:'')+
    (w.errors?' · '+w.errors+' con error · '+w.last_error:'')
  ).join(' | ') : scan.group?'Grupo actual: '+scan.group:'';
  $('scanTerm').textContent=workers.length?workers.filter(([,w])=>!w.group && w.term).map(([id,w])=>'Cuenta '+id+' · '+w.term).join(' | '):scan.terms?'Frase '+scan.position+'/'+scan.terms+': '+scan.term:scan.term;
  $('scanNew').textContent='Invitaciones nuevas: '+scan.new+' · Contactos nuevos: '+(scan.direct||0);
  $('scanErrors').textContent='Con error: '+scan.errors;
  $('scanImages').textContent=[
    'Originales: '+(scan.originals||0), 'Capturas: '+(scan.screenshots||0),
    'Imágenes encontradas: '+(scan.found??scan.images??0),
    'Analizadas: '+(scan.images||0)+' (nuevas: '+(scan.new_images??'—')+')',
    'Ya procesadas: '+(scan.known||0), 'Reutilizadas: '+(scan.reused||0),
    'Pendientes por límite: '+(scan.skipped||0), 'Contactos OCR: '+(scan.ocr_contacts||0),
    'Enlaces QR: '+(scan.qr_links||0), 'Errores de lectura: '+(scan.image_errors||0),
    (scan.elapsed??'—')+' s'
  ].join(' · ');
}
if($('scanStats'))showScan(JSON.parse($('scanStats').dataset.initial));
if(document.body.dataset.busy==='1'){
  async function poll() {
    try {
      const r=await fetch('/estado');
      const job=await r.json();
      showScan(job.scan);
      if(job.state!=='En curso'){
        if(document.body.dataset.page==='historial')location.reload();
        else {$('progress').textContent='Tarea terminada · Consultar historial';$('activity').textContent='Sistema listo';}
        return;
      }else {
        $('progress').textContent=job.scan?'Escaneo en curso · Ver historial':job.label+' · '+job.detail;
        if($('latest'))$('latest').textContent=job.detail;
      }
    }catch { $('progress').textContent='Reconectando con el servidor local…'; }
    setTimeout(poll,1200);
  }
  poll();
}
