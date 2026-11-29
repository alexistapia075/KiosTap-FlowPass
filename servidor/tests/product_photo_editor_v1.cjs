const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

const web = path.resolve(__dirname, '../web');
const app = fs.readFileSync(path.join(web, 'premium_online.js'), 'utf8');
const html = fs.readFileSync(path.join(web, 'premium_online.html'), 'utf8');
const server = fs.readFileSync(path.resolve(__dirname, '../server.py'), 'utf8');

assert.match(app, /name="photo_file"/, 'product editor exposes a photo file input');
assert.match(app, /function productPhotoEditorMarkup\(p\)/, 'editor renders photo preview and upload hint');
assert.match(app, /function updateProductPhotoPreview\(file\)/, 'selected photo is previewed');
assert.match(app, /async function compressProductPhoto\(file\)/, 'large photos are resized/compressed');
assert.match(app, /async function uploadProductPhoto\(bid,pid,file\)/, 'photo upload helper exists');
assert.match(app, /products\/'\+encodeURIComponent\(pid\)\+'\/photo/, 'upload helper targets product photo endpoint');
assert.match(app, /photoFile=form\.elements\.photo_file/, 'save flow reads selected photo');
assert.match(app, /productPhotoSaved=true/, 'save flow confirms photo upload');
assert.match(app, /key!=='photo_file'/, 'draft saving does not serialize a File object');
assert.match(app, /URL\.revokeObjectURL\(state\.productPhotoPreviewUrl\)/, 'preview object URL is cleaned up');
assert.match(html, /kt-product-photo-upload/, 'photo editor styling is included');
assert.match(html, /premium_online\.js\?v=68\.1-product-photo/, 'updated script has a cache-busting version');
assert.match(server, /@app\.post\('\/api\/businesses\/\{bid\}\/products\/\{pid\}\/photo'\)/, 'server upload endpoint exists');

console.log('Product photo editor regression checks passed.');
