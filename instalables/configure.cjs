'use strict';
const fs=require('node:fs'),path=require('node:path');
function origin(value){
 const u=new URL(value);
 if(u.protocol!=='https:'||u.username||u.password||u.port||u.pathname!=='/'||u.search||u.hash||!u.hostname.includes('.')||/^(localhost|127\.|0\.)/.test(u.hostname))throw Error('KIOSTAP_URL debe ser el origen HTTPS público, sin ruta, puerto, usuario ni parámetros.');
 return u.origin;
}
if(require.main===module){
 const url=origin(process.env.KIOSTAP_URL||'');
 fs.writeFileSync(path.join(__dirname,'desktop/server.json'),JSON.stringify({origin:url},null,2)+'\n');
 fs.writeFileSync(path.join(__dirname,'android/app/src/main/res/values/server.xml'),'<?xml version="1.0" encoding="utf-8"?><resources><string name="server_origin" translatable="false">'+url+'</string></resources>\n');
 console.log('Origen configurado: '+url);
}
module.exports={origin};
