/* FlowPass Health V0.1 — ephemeral, synthetic-only UI demonstration.
 * No fetch, XHR, WebSocket, localStorage, cookies, IndexedDB, or prescription.
 * The tabs are SIMULATION roles only, not proof of server authorization.
 */
(() => {
  'use strict';

  const $ = selector => document.querySelector(selector);
  const esc = value => String(value == null ? '' : value).replace(/[&<>"']/g, ch =>
    ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  const units = Object.freeze({
    weight_kg: ['Peso', 'kg'],
    height_cm: ['Talla', 'cm'],
    temperature_c: ['Temperatura', '°C'],
    heart_rate_bpm: ['Frecuencia cardiaca', 'lpm'],
    respiratory_rate_bpm: ['Frecuencia respiratoria', 'rpm'],
    oxygen_saturation_pct: ['Saturación de oxígeno', '%'],
    systolic_mmhg: ['Presión sistólica', 'mmHg'],
    diastolic_mmhg: ['Presión diastólica', 'mmHg']
  });
  const order = Object.keys(units);
  const status = {
    waiting: 'En espera',
    triage: 'En preconsulta',
    ready_for_physician: 'Listo para médico',
    in_consultation: 'En consulta'
  };
  const sections = {
    reception: ['01 / RECEPCIÓN', 'Una llegada. Un turno.', 'Registra un turno ficticio y visualiza el recorrido. La identidad real del paciente nunca se ingresa aquí.'],
    nursing: ['02 / ENFERMERÍA', 'Preconsulta sin fricción.', 'Captura signos vitales con unidades claras y transfiere la información al médico.'],
    doctor: ['03 / CONSULTORIO', 'El contexto antes que la consulta.', 'El médico puede revisar las mediciones y preparar una nota clínica no firmada.']
  };
  const samples = {
    weight_kg:'68.5', height_cm:'172', temperature_c:'36.7',
    heart_rate_bpm:'76', respiratory_rate_bpm:'16', oxygen_saturation_pct:'98',
    systolic_mmhg:'120', diastolic_mmhg:'80'
  };

  function seed() {
    return [
      {id:'syn-001',ticket:'A-001',name:'Paciente ficticio 001',
       state:'waiting',vitals:[],reviewed:false,note:null},
      {id:'syn-002',ticket:'A-002',name:'Paciente ficticio 002',
       state:'ready_for_physician',
       vitals:order.map(key=>({
         code:key,value:samples[key],unit:units[key][1],captured_at:'SIMULADO',
         recorded_by:'Personal ficticio'})),
       reviewed:false,note:null}
    ];
  }

  let tab = 'reception';
  let selected = 'syn-001';
  let visits = seed();
  let nextNumber = 3;

  const patient = () => visits.find(p=>p.id===selected);
  const choose = id => {
    if (visits.some(p=>p.id===id)) selected=id;
  };
  const label = kind => status[kind] || 'Estado desconocido';
  const tag = kind => '<span class="tag '+esc(kind === 'ready_for_physician'?'ready':kind === 'in_consultation'?'consulting':kind)+'">'+esc(label(kind))+'</span>';

  function notice(message, error) {
    const el = $('#notice');
    el.textContent = message;
    el.className = error ? 'notice error' : 'notice';
  }

  function clearNotice() {
    $('#notice').className = 'notice hidden';
    $('#notice').textContent = '';
  }

  function summary() {
    const p=patient();
    return p ? '<small>SELECCIÓN ACTUAL</small><strong>'+esc(p.ticket)+'</strong>'+
      '<p>'+esc(p.name)+'</p>'+tag(p.state) :
      '<small>SELECCIÓN ACTUAL</small><strong>Sin selección</strong>';
  }

  function updateStats() {
    const count = kind => visits.filter(p=>p.state===kind).length;
    $('#stat-waiting').textContent=count('waiting');
    $('#stat-triage').textContent=count('triage');
    $('#stat-ready').textContent=count('ready_for_physician');
    $('#stat-consulting').textContent=count('in_consultation');
    $('#count-reception').textContent=visits.length;
    $('#count-nursing').textContent=count('waiting')+count('triage');
    $('#count-doctor').textContent=count('ready_for_physician')+count('in_consultation');
    $('#selected-summary').innerHTML=summary();
  }

  function patientCard(p, action, text) {
    const active=p.id===selected;
    return '<article class="patient-card" data-patient="'+esc(p.id)+'">'+
      '<div class="patient-info"><span class="ticket-number">'+esc(p.ticket)+'</span>'+
      '<div><h3>'+esc(p.name)+'</h3><p>Consulta general · '+(active?'Turno seleccionado':'Datos ficticios')+'</p></div></div>'+
      '<div class="patient-actions">'+tag(p.state)+
      '<button class="secondary-button" data-select="'+esc(p.id)+'" type="button">Seleccionar</button>'+
      (action?'<button class="primary-button" data-op="'+esc(action)+'" data-id="'+esc(p.id)+'" type="button">'+esc(text)+'</button>':'')+
      '</div></article>';
  }

  function panel(eyebrow, title, description, body, extra) {
    return '<section class="panel"><div class="panel-head"><div>'+
      '<span class="eyebrow">'+esc(eyebrow)+'</span><h2>'+esc(title)+'</h2><p>'+esc(description)+'</p>'+
      '</div>'+(extra||'')+'</div>'+body+'</section>';
  }

  function empty(title, desc) {
    return '<div class="empty"><strong>'+esc(title)+'</strong><p>'+esc(desc)+'</p></div>';
  }

  function receptionView() {
    const list=visits.map(p=>patientCard(p,'','')).join('');
    return panel('MÓDULO RECEPCIÓN','Llegadas y turnos',
      'Todos los turnos corresponden a pacientes ficticios. No hay integración con citas reales.',
      '<div class="patient-list">'+list+'</div>',
      '<button class="primary-button" type="button" data-op="new-arrival">＋ Crear turno ficticio</button>')+
      panel('SITUACIÓN ACTUAL','De recepción a preconsulta',
        'El personal de enfermería inicia la medición. Recepción no puede consultar valores médicos.',
        '<div class="demo-note">Selecciona un turno y entra en Enfermería para iniciar la preconsulta. Este paso representa una transferencia entre perfiles, no un sistema de autorización clínica real.</div>'+
        '<div class="form-actions"><button class="secondary-button" type="button" data-tab="nursing">Ir a enfermería →</button></div>');
  }

  function vitalsForm() {
    return '<form id="vitals-form" autocomplete="off" novalidate>'+
      '<div class="form-grid">'+order.map(key=>'<label class="field">'+esc(units[key][0])+
      '<input name="'+key+'" type="number" step="0.01" inputmode="decimal" min="0.01"'+
      (key==='oxygen_saturation_pct'?' max="100"':'')+
      ' placeholder="—" aria-label="'+esc(units[key][0])+'">'+
      '<small>'+esc(units[key][1])+' · opcional</small></label>').join('')+'</div>'+
      '<div class="form-actions"><small>Debe registrarse al menos una medición; la presión requiere ambos valores.</small>'+
      '<button class="primary-button" type="submit">Guardar y enviar a consultorio →</button></div>'+
      '</form>';
  }

  function nursingView() {
    const queue=visits.filter(p=>p.state==='waiting'||p.state==='triage');
    const p=patient();
    const body=queue.length?'<div class="patient-list">'+queue.map(p=>patientCard(p,
      p.state==='waiting'?'start-triage':'',p.state==='waiting'?'Iniciar preconsulta':'' )).join('')+'</div>':
      empty('Preconsultas al día','No hay turnos esperando preconsulta.');
    let detail='';
    if(p && p.state==='triage') {
      detail=panel('SIGNOS VITALES / '+p.ticket,'Captura de enfermería',
        'Los valores son demostrativos. No utilices pacientes o mediciones reales.',
        vitalsForm());
    } else if(p && p.state==='waiting') {
      detail=panel('SIGUIENTE PASO','Preconsulta disponible',
        'Inicia el turno seleccionado desde la lista superior.',
        '<div class="demo-note">La preconsulta solo se inicia en el área de Enfermería. La interfaz de Recepción no puede registrar ni visualizar signos vitales.</div>');
    } else {
      detail=panel('PANEL DE ENFERMERÍA','Selecciona un turno pendiente',
        'Elige un paciente ficticio en espera para registrar sus mediciones.',
        '<div class="demo-note">Si el paciente ya aparece como listo para consulta, ha terminado esta etapa.</div>');
    }
    return panel('COLA DE ENFERMERÍA','Pacientes por atender',
      'Selecciona un turno y pulsa «Iniciar preconsulta» para capturar medidas.',body)+detail;
  }

  function displayVitals(p) {
    if(!p.vitals.length) return empty('Sin signos registrados','Primero completa la preconsulta.');
    return '<div class="metric-list">'+p.vitals.map(m=>{
      const info=units[m.code]||[m.code,m.unit];
      return '<div class="metric"><span>'+esc(info[0])+'</span>'+
        '<strong>'+esc(m.value)+' <small>'+esc(m.unit)+'</small></strong></div>';
    }).join('')+'</div>';
  }

  function doctorView() {
    const ready=visits.filter(p=>p.state==='ready_for_physician'||p.state==='in_consultation');
    const p=patient();
    const queue=ready.length?'<div class="patient-list">'+ready.map(v=>patientCard(v,
      v.state==='ready_for_physician'?'start-consult':'',
      'Iniciar consulta')).join('')+'</div>':
      empty('Sin pacientes listos','Espera a que Enfermería complete los signos vitales.');
    let detail='';
    if(p && (p.state==='ready_for_physician'||p.state==='in_consultation')) {
      let buttons=p.state==='in_consultation'?
        '<div class="form-actions"><small>Los valores son ficticios y no están interpretados.</small>'+
        (!p.reviewed?'<button class="primary-button" data-op="review-vitals" type="button">Confirmar revisión de signos</button>':
        '<span class="tag ready">✓ Signos revisados</span>')+'</div>':'';
      let draft='';
      if(p.state==='in_consultation' && p.reviewed && !p.note){
        draft='<div class="form-actions"><button class="primary-button" data-op="prepare-note" type="button">Preparar nota de consulta →</button></div>';
      }
      if(p.note){
        draft='<div class="note-layout"><div class="demo-note">Nota prellenada con signos objetivos simulados. No está firmada ni es un documento clínico.</div>'+
          '<form id="medical-note-form" autocomplete="off"><div class="form-grid">'+
          [['subjective','Motivo de consulta'],['objective','Exploración / observaciones'],['assessment','Impresión clínica'],['plan','Plan médico']].map(pair=>
            '<label class="field" style="grid-column:1/-1">'+pair[1]+'<textarea name="'+pair[0]+'" maxlength="800" placeholder="Texto de demostración; no capture información real">'+esc(p.note[pair[0]])+'</textarea></label>'
          ).join('')+'</div><div class="form-actions">'+
          '<span class="tag triage">BORRADOR SIN FIRMA</span>'+
          '<button class="secondary-button" type="submit">Actualizar borrador local</button></div></form></div>';
      }
      detail=panel('CONSULTA ACTUAL / '+p.ticket,'Expediente de demostración',
        'Aquí aparecerían los datos capturados por enfermería, con sus unidades y fecha.',
        '<div class="note-head"><strong>Últimas mediciones</strong>'+
        (p.reviewed?'<span class="tag ready">Revisado por médico</span>':'<span class="tag">Pendiente de revisión</span>')+'</div>'+
        displayVitals(p)+buttons+draft+
        '<div class="document-locked"><strong>Receta digital · No disponible</strong>'+
        '<p>La emisión de recetas, medicamentos, firma y exportación están deshabilitadas. La autorización profesional y los requisitos normativos deben implementarse antes de cualquier uso real.</p></div>');
    } else {
      detail=panel('CONSULTORIO','Selecciona un paciente listo',
        'Una vez concluida la preconsulta, aquí estará la información médica ficticia.',
        '<div class="demo-note">No existe conexión a expedientes de pacientes, recetas ni diagnósticos reales.</div>');
    }
    return panel('AGENDA CLÍNICA','Pacientes listos para consulta',
      'Revisa las visitas que terminaron la preconsulta y comienza la valoración.',queue)+detail;
  }

  function render() {
    const labels=sections[tab];
    $('#section-eyebrow').textContent=labels[0];
    $('#section-title').textContent=labels[1];
    $('#section-description').textContent=labels[2];
    document.querySelectorAll('.nav-item').forEach(button=>{
      const active=button.dataset.tab===tab;
      button.classList.toggle('active',active);
      if(active)button.setAttribute('aria-current','page');
      else button.removeAttribute('aria-current');
    });
    updateStats();
    $('#workspace-view').innerHTML=tab==='reception'?receptionView():
      tab==='nursing'?nursingView():doctorView();
  }

  function parseVitals(form) {
    const measurements=[];
    for(const key of order){
      const value=String(form.elements[key].value||'').trim();
      if(!value) continue;
      if(!/^[0-9]+(?:\.[0-9]{1,2})?$/.test(value)) throw Error('Valor incorrecto: '+units[key][0]);
      const number=Number(value);
      if(!Number.isFinite(number)||number<=0) throw Error('Valor inválido: '+units[key][0]);
      if(key==='oxygen_saturation_pct'&&number>100) throw Error('La saturación debe estar entre 0 y 100%.');
      measurements.push({
        code:key,value:String(number),unit:units[key][1],
        captured_at:'SIMULADO',recorded_by:'Personal ficticio'
      });
    }
    const systolic=measurements.some(m=>m.code==='systolic_mmhg');
    const diastolic=measurements.some(m=>m.code==='diastolic_mmhg');
    if(systolic!==diastolic)throw Error('Registra ambos valores de presión arterial.');
    if(!measurements.length)throw Error('Registra al menos una medición ficticia.');
    return measurements;
  }

  document.addEventListener('click',event=>{
    const button=event.target.closest('button');
    if(!button)return;
    clearNotice();
    if(button.dataset.tab){
      tab=button.dataset.tab;
      render();
      return;
    }
    if(button.dataset.select){
      choose(button.dataset.select);
      render();
      return;
    }
    const op=button.dataset.op;
    if(!op)return;
    let p=visits.find(v=>v.id===button.dataset.id) || patient();
    if(op==='new-arrival'){
      const n=nextNumber++;
      const num=String(n).padStart(3,'0');
      const id='syn-'+num;
      visits.push({id,ticket:'A-'+num,name:'Paciente ficticio '+num,state:'waiting',vitals:[],reviewed:false,note:null});
      selected=id;
      render();
      notice('Turno ficticio A-'+num+' registrado. No se guardó ningún dato real.');
      return;
    }
    if(!p)return;
    if(op==='start-triage'&&tab==='nursing'&&p.state==='waiting'){
      selected=p.id;p.state='triage';
      render();notice('Preconsulta iniciada para '+p.ticket+'.');
    } else if(op==='start-consult'&&tab==='doctor'&&p.state==='ready_for_physician'){
      selected=p.id;p.state='in_consultation';
      render();notice('Consulta ficticia iniciada para '+p.ticket+'.');
    } else if(op==='review-vitals'&&tab==='doctor'&&p.state==='in_consultation'&&p.vitals.length){
      p.reviewed=true;render();notice('Signos vitales revisados en la simulación.');
    } else if(op==='prepare-note'&&tab==='doctor'&&p.state==='in_consultation'&&p.reviewed){
      p.note={subjective:'',objective:'',assessment:'',plan:'',status:'unsigned_draft'};
      render();notice('Nota preparada como borrador local. Sin firma ni receta.');
    }
  });

  document.addEventListener('submit',event=>{
    if(event.target.id==='vitals-form'){
      event.preventDefault();
      const p=patient();
      if(!p||tab!=='nursing'||p.state!=='triage')return;
      try{
        p.vitals=parseVitals(event.target);p.state='ready_for_physician';p.reviewed=false;p.note=null;
        render();notice('Preconsulta completada. El médico puede consultar los datos ficticios.');
      }catch(e){notice(e.message,true)}
    }
    if(event.target.id==='medical-note-form'){
      event.preventDefault();
      const p=patient();
      if(!p||tab!=='doctor'||p.state!=='in_consultation'||!p.reviewed||!p.note)return;
      for(const key of ['subjective','objective','assessment','plan']) {
        p.note[key]=String(event.target.elements[key].value||'').slice(0,800);
      }
      render();notice('Borrador local actualizado. No se ha firmado ni enviado.');
    }
  });

  $('#reset-demo').addEventListener('click',()=>{
    if(!window.confirm('¿Reiniciar la simulación? Los datos ficticios de esta pestaña desaparecerán.'))return;
    tab='reception';selected='syn-001';visits=seed();nextNumber=3;
    render();notice('Simulación reiniciada.');
  });

  render();
})();