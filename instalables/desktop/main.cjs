'use strict';
const {app,BrowserWindow,Menu,dialog,shell,session}=require('electron');
const {sameOrigin,external,download}=require('./policy.cjs');
let origin;
try{origin=new URL(require('./server.json').origin).origin;if(!origin.startsWith('https://'))throw Error('HTTPS requerido')}catch{app.whenReady().then(()=>{dialog.showErrorBox('Configuración incompleta','Configura el dominio comercial antes de compilar.');app.quit()});}
const launch=()=>{
 const win=new BrowserWindow({width:1280,height:900,minWidth:380,minHeight:600,title:'KiosTap + FlowPass',backgroundColor:'#eef6f3',webPreferences:{sandbox:true,contextIsolation:true,nodeIntegration:false,webSecurity:true,allowRunningInsecureContent:false,webviewTag:false,partition:'persist:kiostap'}});
 const wc=win.webContents;
 const guard=(event,url)=>{if(!sameOrigin(url,origin)){event.preventDefault();if(external(url))shell.openExternal(url).catch(()=>{});}};
 wc.on('will-navigate',guard);wc.on('will-redirect',guard);
 wc.on('will-attach-webview',event=>event.preventDefault());
 wc.setWindowOpenHandler(({url})=>{if(sameOrigin(url,origin))wc.loadURL(url).catch(()=>{});else if(external(url))shell.openExternal(url).catch(()=>{});return {action:'deny'}});
 wc.on('did-fail-load',(_event,code,_description,_url,main)=>{if(main&&code!==-3)dialog.showMessageBox(win,{type:'warning',title:'No se pudo conectar',message:'Comprueba tu conexión. Usa Recargar para volver a intentarlo. Un cobro o reserva sin confirmación debe comprobarse en el servidor.'}).catch(()=>{});});
 win.loadURL(origin+'/cloud').catch(()=>{});
};
if(!app.requestSingleInstanceLock())app.quit();
else if(origin){
 app.on('second-instance',()=>{const win=BrowserWindow.getAllWindows()[0];if(win){if(win.isMinimized())win.restore();win.focus();}});
 app.whenReady().then(()=>{
 const ses=session.fromPartition('persist:kiostap');
 ses.setPermissionRequestHandler((_wc,_permission,callback)=>callback(false));ses.setPermissionCheckHandler(()=>false);
 ses.on('will-download',(_event,item)=>{if(!download(item.getURL(),origin))item.cancel();});
 Menu.setApplicationMenu(Menu.buildFromTemplate([
 ...(process.platform==='darwin'?[{role:'appMenu'}]:[]),
 {label:'Aplicación',submenu:[{label:'Inicio',click:()=>BrowserWindow.getFocusedWindow()?.loadURL(origin+'/cloud')},{role:'reload',label:'Recargar'},{label:'Imprimir',accelerator:'CmdOrCtrl+P',click:()=>BrowserWindow.getFocusedWindow()?.webContents.print({silent:false,printBackground:true})},{type:'separator'},{role:'quit',label:'Salir'}]},
 {role:'editMenu',label:'Edición'},{role:'viewMenu',label:'Vista'}]));
 launch();app.on('activate',()=>{if(!BrowserWindow.getAllWindows().length)launch()});
 });
}
app.on('window-all-closed',()=>{if(process.platform!=='darwin')app.quit()});
