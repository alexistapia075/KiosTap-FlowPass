// Run only against a fresh, isolated loopback instance started by this test.
const {chromium}=require('playwright');
const {spawn}=require('node:child_process');
const assert=require('node:assert/strict');
const path=require('node:path');
const {randomUUID}=require('node:crypto');
const password=randomUUID();
const setup=`
import os,tempfile
with tempfile.TemporaryDirectory() as tmp:
    os.environ['MESA_DATA_DIR']=tmp
    os.environ['MESA_PRODUCTION']='0'
    import server,uvicorn,socket
    assert server.DB.parent.resolve()==server.Path(tmp).resolve()
    with server.connection() as db:
        db.execute("INSERT INTO users(id,email,display_name,password_hash,is_platform_admin) VALUES('testroot','root@example.com','Admin',?,1)",(server.new_hash(os.environ.pop("TEST_SECRET")),))
        db.execute("INSERT INTO businesses(id,slug,name,created_at) VALUES('shop','cafe-sol','Café Sol',?)",(server.now(),))
    sock=socket.socket()
    sock.bind(('127.0.0.1',0))
    print('PORT='+str(sock.getsockname()[1]),flush=True)
    uvicorn.Server(uvicorn.Config(server.app,log_level='warning')).run(sockets=[sock])
`;
(async()=>{
 const svc=spawn('python',['-c',setup],{cwd:path.join(__dirname,'..'),env:{...process.env,TEST_SECRET:password},stdio:['ignore','pipe','inherit']});
 let browser;
 try{
  const port=await new Promise((resolve,reject)=>{
   const timer=setTimeout(()=>reject(Error('Timeout starting isolated instance')),30000);
   svc.stdout.on('data',chunk=>{const m=String(chunk).match(/PORT=(\d+)/);if(m){clearTimeout(timer);resolve(m[1])}});
   svc.once('exit',()=>{clearTimeout(timer);reject(Error('Server stopped'))});
  });
  const base='http://127.0.0.1:'+port;
  browser=await chromium.launch();
  const invalid=await fetch(base+'/api/connect/enroll',{
   method:'POST',headers:{'Content-Type':'application/json','X-KT-Connect':'1'},
   body:JSON.stringify({invitation:'test-secret',password:'test-pass'})
  });
  assert.equal(invalid.status,422);
  const errorsBody=await invalid.text();
  assert(!errorsBody.includes('test-secret')&&!errorsBody.includes('test-pass'));
  assert(JSON.parse(errorsBody).detail.some(err=>err.loc.includes('password')));
  const errors=[];
  for(const width of [390,1280]){
   const context=await browser.newContext({viewport:{width,height:900}});
   const page=await context.newPage();
   page.setDefaultTimeout(8000);
   page.on('pageerror',e=>errors.push(e.message));
   await page.goto(base+'/seguridad');
   await page.getByText('Vuelve a KiosTap e inicia sesión.').waitFor();
   await page.goto(base+'/connect');
   await page.fill('#login [name=email]','root@example.com');
   await page.fill('#login [name=password]',password);
   await page.click('#login button');
   await page.getByRole('button',{name:'Equipo',exact:true}).waitFor();
   const shield=await page.context().newPage();
   await shield.goto(base+'/seguridad');
   await shield.waitForSelector('#devices .item');
   assert(await shield.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   assert.equal(await shield.locator('#manage').isVisible(),false);
   await shield.close();
   await page.getByRole('button',{name:'Equipo',exact:true}).click();
   await page.click('#add');
   await page.fill('#worker [name=name]','Persona de prueba');
   await page.fill('#worker [name=email]','staff'+width+'@example.com');
   await page.check('#worker [name=message]');
   await page.check('#assignment input');
   await page.click('#worker button');
   await page.waitForSelector('#share[open]');
   const key=await page.textContent('#key');
   assert(key.length>40);
   await page.click('#done');
   await page.click('#out');
   await page.waitForSelector('#login');
   await page.click('#invite summary');
   await page.fill('#enroll [name=invitation]',key);
   await page.fill('#enroll [name=password]',password);
   await page.click('#enroll button');
   await page.getByText('Cuenta lista.',{exact:false}).waitFor();
   await page.fill('#login [name=password]',password);
   await page.click('#login button');
   await page.waitForSelector('#send');
   assert.equal(await page.locator('#tabs button').count(),1);
   page.on('dialog',dialog=>dialog.accept());
   await page.fill('#send textarea','Prueba de Connect '+width);
   await page.click('#send button');
   await page.locator('#thread').getByText('Prueba de Connect '+width,{exact:false}).waitFor();
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   const walletResponse=await page.goto(base+'/cliente');
   const policy=walletResponse.headers()['content-security-policy'];
   const nonce=await page.locator('script[nonce]').evaluate(el=>el.nonce);
   assert(nonce&&policy.includes("script-src 'self' 'nonce-"+nonce+"'"));
   assert(!/script-src[^;]*unsafe-inline/.test(policy));
   await page.waitForSelector('#auth');
   await page.click('#switch');
   await page.fill('#user','cliente'+width);
   await page.fill('#pass',password);
   await page.fill('#again',password);
   await page.click('#enter');
   await page.waitForSelector('#empty');
   // Only wallet balances are fixtures. Assets, session and navigation use the real server.
   await page.route('**/api/club/me',r=>r.fulfill({json:{username:'Cliente',cards:['Café Sol','Taller'].map((name,i)=>({
    name,slug:'demo'+i,program:{title:'Club',finish:'pine',stamps:true,active:true,visits:3,gift:'Recompensa',minimum:5},stamps:i?2:3
   }))}}));
   await page.reload();
   await page.waitForSelector('#picks button');
   assert.equal(await page.locator('#picks button').count(),2);
   await page.click('#available');
   assert.equal(await page.locator('#picks button').count(),1);
   assert(await page.locator('#cards').getByText('Canjear sellos').isVisible());
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   console.log('Connect and wallet OK',width);
   await context.close();
   const owner=await browser.newPage({viewport:{width,height:900}});
   owner.setDefaultTimeout(9000);
   owner.on('pageerror',e=>errors.push(e.message));
   const made=await owner.request.post(base+'/api/register',{data:{
     email:'owner'+width+'@example.com',password,business_name:'Mercado',slug:'mercado-'+width,
     name:'Owner Demo',template:'blank',accept_terms:true,acknowledge_privacy:true}});
   assert.equal(made.status(),201);
   await owner.goto(base+'/seguridad');
   await owner.click('#manage');
   await owner.fill('#pw',password);
   await owner.click('#submit');
   await owner.waitForSelector('#pair:not([hidden])');
   await owner.waitForFunction(()=>document.querySelector('#qr').naturalWidth>0);
   assert.equal((await owner.locator('#codes').innerText()).trim().split(/\s+/).length,8);
   assert(await owner.evaluate(()=>document.querySelector('#modal').scrollWidth<=document.querySelector('#modal').clientWidth+1));
   await owner.click('#cancel');
   await owner.waitForFunction(()=>document.querySelector('#codes').textContent==='');
   await owner.close();
  }
  assert.deepEqual(errors,[]);
 }finally{
  svc.kill('SIGTERM');await browser?.close();
 }
})().catch(e=>{console.error(e);process.exitCode=1});
