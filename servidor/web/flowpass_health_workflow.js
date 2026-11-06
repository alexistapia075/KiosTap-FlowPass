/* FlowPass Health V0.3: connected development-only synthetic clinical workflow.
 * Real role/clinic/visit authorization is on the local server, never in the UI.
 * There is no storage, export, prescription, diagnosis, real patient or PHI input.
 */
(() => {
  'use strict';
  const $ = s => document.querySelector(s);
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c =>
    ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const endpoint = '/api/flowpass-health/demo';
  const titles = {
    reception: ['01 / RECEPCIÓN','Turnos conectados a la clínica.', 'Crea turnos exclusivamente ficticios y asigna personal desde el servidor local.'],
    nurse: ['02 / ENFERMERÍA','Preconsulta sin fricción.', 'Solo aparecen las visitas asignadas a tu cuenta de enfermería.'],
    physician: ['03 / CONSULTORIO','Contexto antes de la consulta.', 'Revisa signos de las visitas asignadas y crea un borrador sin firma.'],
    clinical_admin: ['ADMINISTRACIÓN / LECTURA','Supervisión de laboratorio.', 'Solo turnos y estado; no tienes acceso a mediciones ni a historia médica.']
  };
  const units = {
    weight_kg:['Peso','kg'],height_cm:['Talla','cm'],
    temperature_c:['Temperatura','°C'],heart_rate_bpm:['Frecuencia cardiaca','lpm'],
    respiratory_rate_bpm:['Frecuencia respiratoria','rpm'],oxygen_saturation_pct:['SpO₂','%'],
    systolic_mmhg:['Sistólica','mmHg'],diastolic_mmhg:['Diastólica','mmHg']
  };
  const stage = {
    waiting:'En espera',triage:'En preconsulta',
    ready_for_physician:'Listo para médico',in_consultation:'En consulta'
  };
  const roleName = {reception:'Recepción',nurse:'Enfermería',physician:'Consultorio',clinical_admin:'Administración'};
  let session=null, visits=[], selected='', detail=null, history=null, draft=null, busy=false;

  function viewTab(){return session?.role==='nurse'?'nursing':session?.role==='physician'?'doctor':'reception'}
  function show(text,error=false) {
    const e=$('#notice');e.textContent=text;e.className='notice'+(error?' error':'');
  }
  function hideNotice(){const e=$('#notice');e.textContent='';e.className='notice hidden'}
  function badge(s){return '<span class="tag '+esc(s==='ready_for_physician'?'ready':s==='in_consultation'?'consulting':s)+'">'+esc(stage[s]||'Desconocido')+'</span>'}
  function box(title,description,content,action='') {
    return '<section class="panel"><div class="panel-head"><div>'+
      '<span class="eyebrow">DATOS DE DEMOSTRACIÓN</span><h2>'+esc(title)+'</h2><p>'+esc(description)+'</p>'+
      '</div>'+action+'</div>'+content+'</section>';
  }
  function empty(text){return '<div class="empty"><strong>'+esc(text)+'</strong><p>No se ha registrado ninguna visita ficticia para este perfil.</p></div>'}
  function card(v,button=''){
    return '<article class="patient-card" data-patient="'+esc(v.visit_id)+'">'+
      '<div class="patient-info"><span class="ticket-number">'+esc(v.ticket_ref)+'</span>'+
      '<div><h3>Paciente ficticio</h3><p>Identificador sintético · '+esc(stage[v.status]||v.status)+'</p></div></div>'+
      '<div class="patient-actions">'+badge(v.status)+
      '<button type="button" class="secondary-button" data-select="'+esc(v.visit_id)+'">Seleccionar</button>'+
      button+'</div></article>';
  }
  function selection(){
    const v=visits.find(v=>v.visit_id===selected);
    return v?'<small>TURNO SELECCIONADO</small><strong>'+esc(v.ticket_ref)+'</strong>'+
      '<p>Clínica ficticia · '+esc(session.clinic_id)+'</p>'+badge(v.status):
      '<small>TURNO SELECCIONADO</small><strong>Sin visitas</strong>';
  }
  function renderStats(){
    const count=s=>visits.filter(v=>v.status===s).length;
    $('#stat-waiting').textContent=count('waiting');
    $('#stat-triage').textContent=count('triage');
    $('#stat-ready').textContent=count('ready_for_physician');
    $('#stat-consulting').textContent=count('in_consultation');
    $('#count-reception').textContent=visits.length;
    $('#count-nursing').textContent=count('waiting')+count('triage');
    $('#count-doctor').textContent=count('ready_for_physician')+count('in_consultation');
    $('#selected-summary').innerHTML=selection();
  }
  function vitalsCards(){
    const list=history?.observations||detail?.observations||[];
    const replaced=new Set(list.map(x=>x.supersedes_id).filter(Boolean));
    const current=list.filter(x=>!replaced.has(x.observation_id));
    return current.length?'<div class="metric-list">'+current.map(x=>{
      const label=units[x.kind]||[x.kind,x.unit];
      return '<div class="metric"><span>'+esc(label[0])+'</span>'+
        '<strong>'+esc(x.value)+' <small>'+esc(x.unit)+'</small></strong></div>';
    }).join('')+'</div>':empty('Sin mediciones registradas');
  }

  function recordHistory(){
    if(!history||!history.observations?.length)return '';
    const observations=history.observations;
    const revisions=observations.filter(x=>x.supersedes_id).length;
    const versions=history.note_versions||[];
    const currentSet=new Set(observations.map(x=>x.supersedes_id).filter(Boolean));
    const panel='<div class="demo-note">Historial de prueba: '+observations.length+
      ' mediciones · '+revisions+' correcciones · '+versions.length+
      ' versiones de nota. No se pueden borrar registros anteriores.</div>';
    const historyRows=observations.map(x=>{
      const unit=units[x.kind]||[x.kind,x.unit];
      const isPrevious=currentSet.has(x.observation_id);
      return '<div class="history-row"><span>'+esc(unit[0])+': <strong>'+esc(x.value)+
       ' '+esc(x.unit)+'</strong></span><small>'+(isPrevious?'Valor anterior':x.supersedes_id?'Valor corregido':'Original')+
       '</small></div>';
    }).join('');
    const versionsRows=versions.length?'<p class="demo-note">Notas sin firma: '+
      versions.map(v=>'v'+esc(v.version)).join(', ')+'</p>':'';
    return '<details class="history-details"><summary>Ver historial y trazabilidad</summary>'+
      panel+'<div class="history-rows">'+historyRows+'</div>'+versionsRows+'</details>';
  }

  function correctionForm(){
    if(session?.role!=='nurse'||!history?.observations?.length)return '';
    const older=new Set(history.observations.map(x=>x.supersedes_id).filter(Boolean));
    const active=history.observations.filter(x=>!older.has(x.observation_id));
    if(!active.length)return '';
    return '<form id="correction-form" autocomplete="off"><div class="form-grid">'+
      '<label class="field">Medición ficticia a corregir<select name="original_id" required>'+
      active.map(x=>'<option value="'+esc(x.observation_id)+'">'+
        esc((units[x.kind]||[x.kind])[0])+': '+esc(x.value)+' '+esc(x.unit)+'</option>').join('')+
      '</select></label>'+
      '<label class="field">Nuevo valor de prueba<input type="number" name="replacement" required min="0.01" step="0.01" inputmode="decimal"></label>'+
      '</div><div class="form-actions"><button type="submit" class="secondary-button">Guardar corrección trazable</button></div></form>';
  }

  async function api(url,method='GET',data){
    const res=await fetch(endpoint+url,{
      method,credentials:'same-origin',cache:'no-store',
      headers:{'Content-Type':'application/json'},
      body:data===undefined?undefined:JSON.stringify(data)
    });
    const value=await res.json().catch(()=>({}));
    if(!res.ok)throw Error(value.detail||'Error de laboratorio ('+res.status+')');
    return value;
  }
  async function refresh(keep=true){
    const result=await api('/visits');
    visits=result.visits||[];
    if(!keep||!visits.some(x=>x.visit_id===selected))selected=visits[0]?.visit_id||'';
    detail=selected?await api('/visits/'+encodeURIComponent(selected)):null;
    history=selected&&['nurse','physician'].includes(session.role)?await api('/visits/'+encodeURIComponent(selected)+'/history'):null;
    render();
  }
  async function select(id){
    if(!visits.some(x=>x.visit_id===id))return;
    selected=id;draft=null;detail=await api('/visits/'+encodeURIComponent(id));
    history=['nurse','physician'].includes(session.role)?await api('/visits/'+encodeURIComponent(id)+'/history'):null;
    render();
  }

  function roleNav(){
    const tab=viewTab();
    document.querySelectorAll('.nav-item').forEach(btn=>{
      const active=btn.dataset.tab===tab;
      btn.disabled=!active;btn.classList.toggle('active',active);
      if(active)btn.setAttribute('aria-current','page');
      else btn.removeAttribute('aria-current');
    });
    $('#active-role').textContent=roleName[session.role]||'Sin rol';
    const [heading,title,description]=titles[session.role];
    $('#section-eyebrow').textContent=heading;
    $('#section-title').textContent=title;
    $('#section-description').textContent=description;
    $('.insight-head p').textContent='Clínica ficticia: '+session.clinic_id+' · Solo se muestran tus visitas autorizadas.';
  }

  function reception(){
    const form=session.role==='reception'?
      '<form id="new-visit" class="form-grid" autocomplete="off"><label class="field">Enfermería asignada'+
      '<select name="nurse_id" required>'+session.team.nurses.map(id=>'<option value="'+esc(id)+'">'+esc(id)+'</option>').join('')+'</select></label>'+
      '<label class="field">Médico asignado<select name="physician_id" required>'+
      session.team.physicians.map(id=>'<option value="'+esc(id)+'">'+esc(id)+'</option>').join('')+'</select></label>'+
      '<div class="form-actions"><button type="submit" class="primary-button">＋ Crear turno ficticio</button></div></form>':
      '<div class="demo-note">Administración: acceso solo a folio y estado. No se muestran signos ni expediente.</div>';
    return box('Recepción · turno ficticio',
      'Los profesionales se seleccionan de la lista autorizada en el servidor; no se ingresan nombres reales.',
      form)+box('Visitas de esta clínica','Los turnos no están vinculados a clientes reales.',
      visits.length?'<div class="patient-list">'+visits.map(v=>card(v)).join('')+'</div>':empty('Sin turnos registrados'));
  }

  function nursing(){
    const queue=visits.filter(v=>v.status==='waiting'||v.status==='triage');
    let operation='';
    if(detail?.status==='triage') {
      operation='<form id="vitals-form" autocomplete="off"><div class="form-grid">'+
        Object.entries(units).map(([key,label])=>'<label class="field">'+esc(label[0])+
        '<input type="number" name="'+esc(key)+'" min="0.01" step="0.01" inputmode="decimal" placeholder="—">'+
        '<small>'+esc(label[1])+' · opcional</small></label>').join('')+
        '</div><div class="form-actions"><small>Se permite guardar una o varias mediciones ficticias.</small>'+
        '<button type="submit" class="primary-button">Guardar preconsulta →</button></div></form>';
    } else if(detail?.status==='waiting') {
      operation='<button type="button" class="primary-button" data-op="start-triage" data-id="'+esc(selected)+'">Iniciar preconsulta</button>';
    } else {
      operation='<div class="demo-note">Selecciona un turno pendiente. No puedes modificar la preconsulta tras entregarla.</div>';
    }
    return box('Pacientes asignados a enfermería',
      'La API verifica que tu cuenta esté asignada a cada visita, no solamente que tengas rol de enfermería.',
      queue.length?'<div class="patient-list">'+queue.map(v=>card(v)).join('')+'</div>':empty('Sin preconsultas pendientes'))+
      box('Captura de signos vitales','Los valores, unidades y fecha pasan al consultorio después de validarse.',
        operation+(detail?.status==='ready_for_physician'?(recordHistory()+correctionForm()):''));
  }

  function physician(){
    const queue=visits.filter(v=>v.status==='ready_for_physician'||v.status==='in_consultation');
    const st=detail?.status;
    let work='';
    if(st==='ready_for_physician') {
      work='<button type="button" data-op="start-consultation" data-id="'+esc(selected)+'" class="primary-button">Iniciar consulta →</button>';
    } else if(st==='in_consultation') {
      work='<div class="note-head"><strong>Signos vitales de enfermería</strong>'+
        (detail.reviewed_by?'<span class="tag ready">Revisados</span>':'<span class="tag">Pendientes de revisar</span>')+'</div>'+
        vitalsCards()+recordHistory()+
        (!detail.reviewed_by?'<div class="form-actions"><button type="button" class="primary-button" data-op="review-vitals" data-id="'+esc(selected)+'">Revisar signos</button></div>':
        !draft?'<div class="form-actions"><button type="button" class="primary-button" data-op="prepare-note" data-id="'+esc(selected)+'">Preparar nota sin firmar</button></div>':
        '<div class="demo-note">Borrador generado desde signos objetivos ficticios. Sin firma, sin validez clínica.</div>'+
        '<form id="note-form" autocomplete="off"><div class="form-grid">'+
          [['subjective','Motivo de consulta'],['objective','Observaciones'],['assessment','Valoración'],['plan','Plan']].map(([key,label])=>
          '<label class="field" style="grid-column:1/-1">'+esc(label)+
          '<textarea maxlength="500" name="'+key+'" placeholder="Solo texto ficticio">'+esc(draft[key]||'')+'</textarea></label>').join('')+
        '</div><div class="form-actions"><span class="tag triage">BORRADOR SIN FIRMA</span>'+
        '<button type="submit" class="secondary-button">Actualizar borrador en memoria</button></div></form>');
    } else work='<div class="demo-note">Selecciona una visita que haya completado la preconsulta.</div>';
    work+='<div class="document-locked"><strong>Receta médica bloqueada</strong>'+
      '<p>La API no permite emitir recetas, firmar notas ni exportar datos de pacientes.</p></div>';
    return box('Consultas asignadas','No aparecen turnos asignados a otros médicos.',
      queue.length?'<div class="patient-list">'+queue.map(v=>card(v)).join('')+'</div>':empty('No hay pacientes listos'))+
      box('Área de consulta','El médico revisa las mediciones antes de crear cualquier nota.',work);
  }

  function render(){
    if(!session)return;
    roleNav();renderStats();
    $('#workspace-view').innerHTML=session.role==='nurse'?nursing():session.role==='physician'?physician():reception();
  }

  function vitalsFrom(form){
    const result={};
    for(const key of Object.keys(units)){
      const value=String(form.elements[key].value||'').trim();
      if(!value)continue;
      if(!/^[0-9]+(?:\.[0-9]{1,2})?$/.test(value))throw Error('Valor no válido: '+units[key][0]);
      const numeric=Number(value);
      if(!Number.isFinite(numeric)||numeric<=0)throw Error('Valor no válido: '+units[key][0]);
      result[key]=value;
    }
    if(!Object.keys(result).length)throw Error('Registra al menos una medición ficticia');
    if(('systolic_mmhg' in result)!==('diastolic_mmhg' in result))throw Error('La presión requiere ambos valores');
    if(Number(result.oxygen_saturation_pct)>100)throw Error('El porcentaje de saturación no puede superar 100');
    return result;
  }

  async function task(action){
    if(busy)return;
    busy=true;
    try{hideNotice();await action()}catch(err){show(err.message,true)}
    finally{busy=false}
  }
  document.addEventListener('click',event=>{
    const button=event.target.closest('button');if(!button||button.disabled)return;
    if(button.dataset.select){
      task(async()=>{await select(button.dataset.select);hideNotice()});return;
    }
    const op=button.dataset.op,id=button.dataset.id;if(!op||!id)return;
    const route={
      'start-triage':'start-triage',
      'start-consultation':'start-consultation',
      'review-vitals':'review-vitals',
      'prepare-note':'prepare-note'
    }[op];
    if(!route)return;
    task(async()=>{
      const response=await api('/visits/'+encodeURIComponent(id)+'/'+route,'POST',{});
      if(op==='prepare-note')draft=response;
      await refresh();
      show(op==='prepare-note'?'Borrador ficticio creado sin firma.':'Etapa actualizada y verificada por el servidor.');
    });
  });

  document.addEventListener('submit',event=>{
    if(!['new-visit','vitals-form','note-form','correction-form'].includes(event.target.id))return;
    event.preventDefault();
    const form=event.target;
    task(async()=>{
      if(form.id==='new-visit'){
        const response=await api('/visits','POST',{
          nurse_id:form.elements.nurse_id.value,physician_id:form.elements.physician_id.value
        });
        selected=response.visit_id;draft=null;await refresh();
        show('Turno ficticio creado y asignado al equipo clínico local.');
      } else if(form.id==='vitals-form'){
        const values=vitalsFrom(form);
        await api('/visits/'+encodeURIComponent(selected)+'/complete-triage','POST',{measurements:values});
        await refresh();show('Preconsulta ficticia entregada al médico asignado.');
      } else if(form.id==='correction-form'){
        await api('/visits/'+encodeURIComponent(selected)+'/corrections','POST',{
          original_id:form.elements.original_id.value,replacement:form.elements.replacement.value
        });
        await refresh();show('Corrección ficticia guardada sin sobrescribir la medición original.');
      } else if(form.id==='note-form'&&draft){
        for(const key of ['subjective','objective','assessment','plan']){
          draft[key]=String(form.elements[key].value||'').slice(0,500);
        }
        render();show('Borrador actualizado únicamente en esta pestaña. Sin firma.');
      }
    });
  });

  $('#reset-demo').addEventListener('click',()=>task(async()=>{await refresh();show('Panel actualizado desde la API local.')}));

  (async()=>{
    try{
      session=await api('/session');
      if(!session.synthetic_only)throw Error('Este laboratorio no permite datos clínicos reales.');
      await refresh(false);
    }catch(err){
      $('#workspace-view').innerHTML='<section class="panel"><h2>Acceso al laboratorio no disponible</h2><p>Se necesita una cuenta de prueba con perfil clínico autorizado en el servidor local.</p></section>';
      show(err.message,true);
    }
  })();
})();