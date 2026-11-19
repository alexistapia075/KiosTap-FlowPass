/* KiosTap V64 — one inline SVG icon language for the web/PWA operator.
   Lucide-style 24×24 outlines, stroke 1.85, round caps and joins.
   Local asset: no CDN, external fonts, sprite requests or emoji fallback. */
(function(root){
 'use strict';
 const paths=Object.freeze({
  home:'<path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z"/>',
  plus:'<path d="M12 5v14M5 12h14"/>',
  menu:'<path d="M4 7h16M4 12h16M4 17h16"/>',
  'chef-hat':'<path d="M6 13a4 4 0 0 1 .3-7.9A5 5 0 0 1 15 5a4 4 0 0 1 3 8v6H6v-6zM6 16h12"/>',
  'credit-card':'<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18M7 15h3"/>',
  'more-horizontal':'<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
  settings:'<path d="M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Z"/><path d="m19.5 14.6 1.1.9-1.2 2.1-1.4-.4a8.4 8.4 0 0 1-1.6.9l-.3 1.5h-2.4l-.3-1.5a8.4 8.4 0 0 1-1.7-.9l-1.4.4-1.2-2.1 1.1-.9a8 8 0 0 1 0-1.8l-1.1-.9 1.2-2.1 1.4.4a8.4 8.4 0 0 1 1.7-.9l.3-1.5h2.4l.3 1.5a8.4 8.4 0 0 1 1.6.9l1.4-.4 1.2 2.1-1.1.9a8 8 0 0 1 0 1.8Z" transform="translate(-2 -2)"/>',
  'volume-2':'<path d="M11 5 6 9H3v6h3l5 4V5ZM15 9a5 5 0 0 1 0 6M18 6a9 9 0 0 1 0 12"/>',
  'volume-x':'<path d="M11 5 6 9H3v6h3l5 4V5ZM16 10l5 5M21 10l-5 5"/>',
  'volume-1':'<path d="M11 5 6 9H3v6h3l5 4V5ZM15 9a5 5 0 0 1 0 6"/>',
  'shopping-cart':'<circle cx="9" cy="21" r="1"/><circle cx="20" cy="21" r="1"/><path d="M1 2h2l3.5 13.2a2 2 0 0 0 1.9 1.5h10.5a2 2 0 0 0 1.9-1.5L23 6H4"/>',
  'clipboard-list':'<rect x="5" y="4" width="14" height="17" rx="2"/><rect x="9" y="2" width="6" height="4" rx="1"/><path d="M9 11h6M9 15h6"/>',
  'notebook-pen':'<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 3v18M12 10h4M12 14h4"/>',
  'layout-dashboard':'<rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/>',
  'chart-column':'<path d="M3 3v18h18M7 14v4M12 9v9M17 5v13"/>',
  'book-open':'<path d="M12 7c-3-3-6-3-9-2v14c3-1 6-1 9 2 3-3 6-3 9-2V5c-3-1-6-1-9 2ZM12 7v14"/>',
  'book-text':'<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 3v18M11 8h5M11 12h5"/>',
  users:'<circle cx="9" cy="8" r="3"/><path d="M3 20v-2a6 6 0 0 1 12 0v2M16 5a3 3 0 0 1 0 6M18 14a5 5 0 0 1 3 5v1"/>',
  'user-round':'<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  store:'<path d="M4 10v11h16V10M3 10l2-7h14l2 7H3ZM9 21v-8h6v8M3 10a3 3 0 0 0 6 0 3 3 0 0 0 6 0 3 3 0 0 0 6 0"/>',
  utensils:'<path d="M3 2v7a3 3 0 0 0 6 0V2M6 2v20M14 22V6c0-2 2-4 5-4v20"/>',
  'utensils-crossed':'<path d="M6 2v7a3 3 0 0 0 6 0V2M9 2v20M17 2v20M21 2c-3 0-4 2-4 5v5h4"/>',
  'calendar-days':'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4M17 3v4M3 10h18M7 14h3M14 14h3M7 18h3"/>',
  'scan-line':'<path d="M7 3H5a2 2 0 0 0-2 2v2M17 3h2a2 2 0 0 1 2 2v2M3 17v2a2 2 0 0 0 2 2h2M21 17v2a2 2 0 0 1-2 2h-2M4 12h16"/>',
  'qr-code':'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM21 14v3M14 21h3M21 21h-3"/>',
  'package-open':'<path d="m12 3 9 5-9 5-9-5 9-5ZM3 8v9l9 5 9-5V8M12 13v9"/>',
  'package':'<path d="m12 2 9 5v10l-9 5-9-5V7l9-5ZM3 7l9 5 9-5M12 12v10"/>',
  'file-clock':'<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h5M14 2v6h6M14 2l6 6"/><circle cx="17" cy="17" r="5"/><path d="M17 14v3l2 1"/>',
  'file-text':'<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-6-6ZM14 2v6h6M8 13h8M8 17h8"/>',
  'lock-keyhole':'<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4M12 15v3"/>',
  lock:'<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  shield:'<path d="m12 2 9 4v6c0 6-4 9-9 10-5-1-9-4-9-10V6l9-4ZM9 12l2 2 4-4"/>',
  'alert-triangle':'<path d="m11 3-9 16a2 2 0 0 0 2 3h16a2 2 0 0 0 2-3L13 3a1 1 0 0 0-2 0ZM12 9v4M12 17h.01"/>',
  'circle-check':'<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
  'arrow-up-right':'<path d="M7 17 17 7M7 7h10v10"/>',
  'arrow-left':'<path d="m12 19-7-7 7-7M5 12h14"/>',
  'chevron-down':'<path d="m6 9 6 6 6-6"/>',
  'chevron-right':'<path d="m9 18 6-6-6-6"/>',
  'arrow-up':'<path d="m5 12 7-7 7 7M12 5v14"/>',
  'arrow-down-to-line':'<path d="M12 3v12m-4-4 4 4 4-4M4 20h16"/>',
  'refresh-cw':'<path d="M20 7v5h-5M4 17v-5h5M5.5 9A7 7 0 0 1 17 6l3 6M4 12l3 6a7 7 0 0 0 11.5-3"/>',
  'log-out':'<rect x="3" y="3" width="9" height="18" rx="2"/><path d="M12 12h9m-4-4 4 4-4 4"/>',
  'x':'<path d="M18 6 6 18M6 6l12 12"/>',
  'search':'<circle cx="11" cy="11" r="7"/><path d="m16 16 5 5"/>',
  'camera':'<path d="M14 4h-4l-2 3H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-4l-2-3Z"/><circle cx="12" cy="13" r="4"/>',
  'volume-off':'<path d="M11 5 6 9H3v6h3l5 4V5ZM16 9l5 6M21 9l-5 6"/>',
  'bell-ring':'<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4M3 6l2-2m16 2-2-2"/>',
  'receipt':'<path d="M4 3h16v19l-4-2-4 2-4-2-4 2V3ZM8 8h8M8 12h8M8 16h5"/>',
  'hand-coins':'<circle cx="16" cy="6" r="3"/><path d="M2 14h4l3-2h4a2 2 0 0 1 0 4H9m-7 2h10l6-3a2 2 0 0 1 3 1l-2 3-7 3H2"/>',
  'sparkles':'<path d="m12 3 1.5 5.5L19 10l-5.5 1.5L12 17l-1.5-5.5L5 10l5.5-1.5L12 3ZM20 15l.7 2.3L23 18l-2.3.7L20 21l-.7-2.3L17 18l2.3-.7L20 15Z"/>',
  'sun':'<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.9 4.9 6.3 6.3m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  'moon':'<path d="M20 14.1A8.5 8.5 0 0 1 9.9 4 8.6 8.6 0 1 0 20 14.1Z"/>',
  'sliders-horizontal':'<path d="M3 7h8M15 7h6M3 17h3m4 0h11"/><circle cx="13" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>',
  'table-2':'<rect x="3" y="5" width="18" height="13" rx="2"/><path d="M3 11h18M9 11v7M15 11v7M6 18v3M18 18v3"/>',
  'panel-top':'<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18"/>',
  'ticket':'<path d="M4 5h16v4a3 3 0 0 0 0 6v4H4v-4a3 3 0 0 0 0-6V5ZM12 6v2M12 11v2M12 16v2"/>',
  'archive':'<rect x="3" y="4" width="18" height="4" rx="1"/><path d="M5 8v12h14V8M10 12h4"/>',
  'rotate-ccw':'<path d="M3 11a9 9 0 1 0 3-6L3 8M3 3v5h5"/>'
 });
 const pageNames=Object.freeze({
  services:'home',dashboard:'layout-dashboard',orders:'plus',
  catalog:'book-open',cashier:'credit-card',finance:'chart-column',
  kitchen:'chef-hat',history:'clipboard-list',products:'book-text',
  staff:'users',settings:'settings',audit:'file-clock',platform:'shield',
  more:'more-horizontal'
 });
 function svg(name,size=22){
  const key=Object.prototype.hasOwnProperty.call(paths,name)?name:'circle-check';
  const bounded=Number.isFinite(+size)?Math.max(14,Math.min(32,Math.round(+size))):22;
  return '<svg class="kt-ui-icon" data-icon="'+key+'" width="'+bounded+'" height="'+bounded+
    '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'+paths[key]+'</svg>';
 }
 root.KiosTapIcons=Object.freeze({svg,page:(name,size=22)=>svg(pageNames[name]||'more-horizontal',size),names:()=>Object.keys(paths)});
})(window);
