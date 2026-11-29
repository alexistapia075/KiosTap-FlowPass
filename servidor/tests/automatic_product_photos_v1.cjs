const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

const web = path.resolve(__dirname, '../web');
const app = fs.readFileSync(path.join(web, 'premium_online.js'), 'utf8');
const html = fs.readFileSync(path.join(web, 'premium_online.html'), 'utf8');
const server = fs.readFileSync(path.resolve(__dirname, '../server.py'), 'utf8');

assert.doesNotThrow(() => new Function(app), 'operator JS must compile');
assert.match(server, /CREATE TABLE IF NOT EXISTS menu_photo_settings/, 'per-business setting table exists');
assert.match(server, /photo_source_url/);
assert.match(server, /photo_license/);
assert.match(server, /photo_credit/);
assert.match(server, /for col in .*photo_source_url.*photo_license.*photo_credit/, 'existing product tables migrate photo metadata columns');
assert.match(server, /@app\.get\('\/api\/businesses\/\{bid\}\/menu-photo-settings'\)/, 'owner can read auto-photo setting');
assert.match(server, /@app\.put\('\/api\/businesses\/\{bid\}\/menu-photo-settings'\)/, 'owner can change auto-photo setting');
assert.match(server, /@app\.post\('\/api\/businesses\/\{bid\}\/products\/\{pid\}\/auto-photo'\)/, 'auto-photo endpoint exists');
assert.match(server, /menu_photo_settings WHERE business_id/);
assert.match(server, /gsrsearch/);
assert.match(server, /license_name\.lower\(\)/);
assert.match(server, /is_cc0/);
assert.match(server, /is_public_domain/);
assert.match(server, /parsed\.hostname!='upload\.wikimedia\.org'/, 'image download is restricted to Commons upload host');
assert.match(server, /photo_source_url=\?,photo_license=\?,photo_credit=\?/);
assert.match(server, /photo_auto_added/);
assert.match(server, /im\.save\(dest\/filename,'WEBP'/, 'automatic images are resized and stored locally');
assert.match(server, /photo_source_url=NULL,photo_license=NULL,photo_credit=NULL/, 'manual uploads clear auto-image metadata');

assert.match(app, /async function loadAutoPhotoSettings\(\)/, 'setting loads per business');
assert.match(app, /async function saveAutoPhotoSettings\(enabled\)/, 'setting persists to server');
assert.match(app, /async function autoFillMissingProductPhotos\(confirmRun=true\)/, 'bulk fill function exists');
assert.match(app, /path\.endsWith\('\/auto-photo'\)\?18000:14000/, 'auto-photo requests get a longer timeout');
assert.match(app, /\.slice\(0,20\)/, 'bulk searches are limited to 20 images per batch');
assert.match(app, /\/menu-photo-settings/);
assert.match(app, /auto-photo-toggle/);
assert.match(app, /auto-photo-fill/);
assert.match(app, /state\.autoProductPhotosEnabled&&!previousPhoto/, 'new products without an image auto-search only while enabled');
assert.match(app, /previousPhoto=state\.products\.find/);
assert.match(app, /autoPhotoProgress/);
assert.match(app, /autoProductPhotosEnabled&&state\.bid===bid/, 'imported products get photos when auto mode is enabled');
assert.match(app, /Wikimedia Commons/);
assert.match(html, /kt-auto-photo-panel/);
assert.match(html, /kt-auto-photo-switch/);
assert.match(html, /premium_online\.js\?v=68\.3-auto-photos-retry/, 'cache-busted catalog JS is included');


assert.match(server, /def commons_fetch_bytes\(url,max_bytes,timeout=5/, 'Commons fetch helper exists');
assert.match(server, /retryable=\(429,500,502,503,504\)/, 'temporary upstream failures are retried');
assert.match(server, /Retry-After/, 'Commons Retry-After is respected');
assert.match(server, /time\.sleep\(min\(delay,8\.0\)\)/, 'retry backoff is bounded');
assert.match(server, /contact: grupofata\.intl@gmail\.com/, 'Commons requests use a descriptive contact User-Agent');
assert.match(server, /commons_fetch_bytes\(request_url,1_500_000,timeout=5\)/, 'Commons API search uses retry helper');
assert.match(server, /commons_fetch_bytes\(image_url,6\*1024\*1024,timeout=6/, 'image download uses retry helper');

assert.match(app, /path\.endsWith\('\/auto-photo'\)\?60000:14000/, 'auto-photo timeout allows upstream retries');
assert.match(app, /setTimeout\(resolve,1400\)/, 'bulk searches are spaced to respect Commons rate limits');
assert.match(app, /let consecutiveErrors=0/, 'bulk fill tracks consecutive upstream failures');
assert.match(app, /if\(consecutiveErrors>=3\)/, 'bulk fill pauses after repeated upstream failures');
assert.match(app, /Wikimedia no respondió tras varios intentos/, 'bulk fill explains when it pauses');

console.log('Automatic product photo regression checks passed.');
