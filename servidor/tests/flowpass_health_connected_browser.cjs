/* Browser regression against an isolated synthetic API fixture.
 * Python integration tests independently exercise the REAL authorization API.
 */
const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');

async function test(engine){
 const browser=await engine.launch({headless:true});
 try{
  const state={visit:null};
  const roles=[
    {role:'reception',user_id:'synthetic-reception',clinic_id:'clinic-test',
     team:{nurses:['synthetic-nurse'],physicians:['synthetic-doctor']}},
    {role:'nurse',user_id:'synthetic-nurse',clinic_id:'clinic-test',
     team:{nurses:[],physicians:[]}},
    {role:'physician',user_id:'synthetic-doctor',clinic_id:'clinic-test',
     team:{nurses:[],physicians:[]}}
  ];
  async function createPage(actor){
    const ctx=await browser.newContext({viewport:{width:390,height:844},serviceWorkers:'block'});
    const page=await ctx.newPage();
    await page.route('**/api/flowpass-health/demo/**',async route=>{
      const req=route.request(),url=new URL(req.url()),path=url.pathname;
      const base='/api/flowpass-health/demo',verb=req.method();
      const reply=(data,status=200)=>route.fulfill({status,contentType:'application/json',
        headers:{'Cache-Control':'no-store'},body:JSON.stringify(data)});
      if(path===base+'/session'&&verb==='GET')return reply({...actor,synthetic_only:true});
      if(path===base+'/visits'&&verb==='GET'){
        const v=state.visit;
        const visible=v&&(actor.role==='reception'||
          (actor.role==='nurse'&&v.nurse_id===actor.user_id)||
          (actor.role==='physician'&&v.physician_id===actor.user_id));
        return reply({visits:visible?[{visit_id:v.id,ticket_ref:v.ticket_ref,status:v.status}]:[]});
      }
      if(path===base+'/visits'&&verb==='POST'){
        if(actor.role!=='reception')return reply({detail:'No permitido'},403);
        const body=JSON.parse(req.postData());
        state.visit={id:'syn-001',ticket_ref:'TEST-001',status:'waiting',
          nurse_id:body.nurse_id,physician_id:body.physician_id,observations:[],reviewed_by:null};
        return reply({visit_id:state.visit.id,ticket_ref:state.visit.ticket_ref,status:'waiting'},201);
      }
      const matched=path.match(/\/visits\/([^/]+)(?:\/([^/]+))?$/);
      if(!matched||!state.visit||matched[1]!==state.visit.id)return reply({detail:'No existe'},404);
      const v=state.visit,action=matched[2];
      if(verb==='GET'&&action==='history'){
        if(actor.role==='reception')return reply({detail:'No autorizado'},403);
        return reply({synthetic_only:true,note_versions:[],
          observations:v.observations});
      }
      if(verb==='GET'&&!action){
        if(actor.role==='nurse'&&v.nurse_id!==actor.user_id)return reply({detail:'Denegado'},403);
        if(actor.role==='physician'&&v.physician_id!==actor.user_id)return reply({detail:'Denegado'},403);
        return reply({
          visit_id:v.id,ticket_ref:v.ticket_ref,status:v.status,
          ...(actor.role==='reception'?{}:{
            observations:v.observations,
            ...(actor.role==='physician'?{reviewed_by:v.reviewed_by}:{}),
          })
        });
      }
      if(action==='corrections'&&verb==='POST'&&actor.role==='nurse'){
        const body=JSON.parse(req.postData());
        const previous=v.observations.find(x=>x.observation_id===body.original_id);
        if(!previous)return reply({detail:'No existe'},404);
        v.observations.push({...previous,value:body.replacement,
          observation_id:'TEST-'+(v.observations.length+1),supersedes_id:previous.observation_id});
        return reply({observation_id:v.observations.at(-1).observation_id,synthetic_only:true});
      }
      if(action==='start-triage'&&actor.role==='nurse'&&v.status==='waiting'){
        v.status='triage';return reply({status:v.status});
      }
      if(action==='complete-triage'&&actor.role==='nurse'&&v.status==='triage'){
        const m=JSON.parse(req.postData()).measurements;
        v.observations=Object.entries(m).map(([kind,value],i)=>({
          kind,value:String(value),unit:kind==='temperature_c'?'°C':kind.includes('mmhg')?'mmHg':'%',
          captured_at:'SIMULATED',recorded_by:actor.user_id,
          observation_id:'TEST-'+(i+1),supersedes_id:null
        }));
        v.status='ready_for_physician';return reply({status:v.status});
      }
      if(action==='start-consultation'&&actor.role==='physician'&&v.status==='ready_for_physician'){
        v.status='in_consultation';return reply({status:v.status});
      }
      if(action==='review-vitals'&&actor.role==='physician'&&v.status==='in_consultation'){
        v.reviewed_by=actor.user_id;return reply({reviewed_by:v.reviewed_by});
      }
      if(action==='prepare-note'&&actor.role==='physician'&&v.reviewed_by===actor.user_id){
        return reply({visit_id:v.id,status:'unsigned_draft',
          subjective:'',objective:'',assessment:'',plan:'',
          vitals:v.observations,prescription:{status:'not_created',medications:[]}});
      }
      return reply({detail:'Operación no permitida'},403);
    });
    await page.goto('http://127.0.0.1:8765/flowpass_health_workflow.html',{waitUntil:'domcontentloaded'});
    await page.locator('#active-role').filter({hasText:/Recepción|Enfermería|Consultorio/}).waitFor({timeout:14000});
    return {ctx,page};
  }
  const r=await createPage(roles[0]),reception=r.page;
  assert.equal(await reception.locator('#count-reception').innerText(),'0');
  assert.equal(await reception.locator('button[data-tab="nursing"]').isDisabled(),true);
  await reception.locator('#new-visit button[type="submit"]').click();
  await reception.waitForFunction(()=>document.querySelector('#count-reception')?.textContent==='1');
  assert.equal(state.visit.physician_id,'synthetic-doctor');
  assert.equal(await reception.locator('[name="temperature_c"]').count(),0,'Reception never sees vital input');

  const n=await createPage(roles[1]),nurse=n.page;
  assert.equal(await nurse.locator('#active-role').innerText(),'Enfermería');
  await nurse.locator('button[data-op="start-triage"]').click();
  await nurse.locator('#vitals-form [name="temperature_c"]').fill('36.7');
  await nurse.locator('#vitals-form [name="systolic_mmhg"]').fill('120');
  await nurse.locator('#vitals-form [name="diastolic_mmhg"]').fill('80');
  await nurse.locator('#vitals-form button[type="submit"]').click();
  await nurse.waitForFunction(()=>document.querySelector('#stat-ready')?.textContent==='1');
  assert.equal(state.visit.status,'ready_for_physician');
  assert.equal(await nurse.locator('button[data-tab="doctor"]').isDisabled(),true);
  await nurse.locator('#correction-form [name="original_id"]').selectOption('TEST-1');
  await nurse.locator('#correction-form [name="replacement"]').fill('37.1');
  await nurse.locator('#correction-form button[type="submit"]').click();
  await nurse.locator('#notice').filter({hasText:/Corrección ficticia/}).waitFor();
  assert.equal(state.visit.observations.length,4);


  const d=await createPage(roles[2]),doctor=d.page;
  assert.equal(await doctor.locator('#active-role').innerText(),'Consultorio');
  await doctor.locator('button[data-op="start-consultation"]').click();
  // The API request and re-render are asynchronous; assert the corrected
  // measurement only once the consult UI has finished updating.
  await doctor.locator('.metric').filter({hasText:'37.1'}).waitFor({
    state:'visible', timeout:8000
  });
  await doctor.locator('button[data-op="review-vitals"]').click();
  await doctor.locator('button[data-op="prepare-note"]').waitFor({state:'visible',timeout:8000});
  await doctor.locator('button[data-op="prepare-note"]').click();
  await doctor.locator('#note-form [name="assessment"]').fill('Prueba sintética exclusivamente');
  await doctor.locator('#note-form button[type="submit"]').click();
  assert.equal(await doctor.locator('#note-form [name="assessment"]').inputValue(),'Prueba sintética exclusivamente');
  assert.match(await doctor.locator('#workspace-view').innerText(),/BORRADOR SIN FIRMA/);
  assert.match(await doctor.locator('#workspace-view').innerText(),/Receta médica bloqueada/);
  assert.equal(await doctor.locator('button:has-text("Firmar")').count(),0);

  await doctor.reload({waitUntil:'domcontentloaded'});
  await doctor.waitForFunction(()=>document.querySelector('#stat-consulting')?.textContent==='1');
  assert.equal(await doctor.locator('#note-form').count(),0,'Unsigned draft is not persisted');
  assert.equal(await doctor.evaluate(()=>localStorage.length),0,'No PHI stored in localStorage');
  await doctor.setViewportSize({width:1280,height:780});
  assert.equal(await doctor.locator('#workspace-view').isVisible(),true);
  console.log(engine.name()+': connected synthetic workflow and role-safe interface passed');
  for(const item of [r,n,d])await item.ctx.close();
 }finally{await browser.close()}
}
(async()=>{for(const engine of [chromium,webkit])await test(engine)})()
 .catch(e=>{console.error(e);process.exitCode=1});
