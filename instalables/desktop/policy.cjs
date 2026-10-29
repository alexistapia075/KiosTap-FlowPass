'use strict';
function sameOrigin(value,origin){try{const u=new URL(value);return u.origin===origin&&!u.username&&!u.password&&u.protocol==='https:'}catch{return false}}
function external(value){try{const u=new URL(value);return u.protocol==='https:'&&!u.username&&!u.password&&['wa.me','api.whatsapp.com'].includes(u.hostname)}catch{return false}}
function download(value,origin){try{const u=new URL(value);return sameOrigin(value,origin)||(u.protocol==='blob:'&&u.origin===origin)}catch{return false}}
module.exports={sameOrigin,external,download};
