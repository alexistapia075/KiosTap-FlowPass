/* KiosTap brand contrast V21. Keep the business' exact chosen background color,
   but derive separate readable foreground and ink colors. No app/business API calls. */
(function(root){
 'use strict';
 const FALLBACK='#177b62';
 const HEX=/^#[0-9a-fA-F]{6}$/;
 const DARK='#112f29';
 const WHITE='#ffffff';
 function rgb(hex){const s=hex.slice(1);return [0,2,4].map(i=>parseInt(s.slice(i,i+2),16));}
 function relativeLuminance(rgbValue){
  const c=rgbValue.map(v=>{const s=v/255;return s<=.04045?s/12.92:((s+.055)/1.055)**2.4;});
  return .2126*c[0]+.7152*c[1]+.0722*c[2];
 }
 function ratio(a,b){const l1=relativeLuminance(rgb(a)),l2=relativeLuminance(rgb(b));return (Math.max(l1,l2)+.05)/(Math.min(l1,l2)+.05);}
 function hexColor(v){const s=String(v||'');return HEX.test(s)?s.toLowerCase():FALLBACK;}
 function darkerText(background){
  const values=rgb(background);
  // Darken ONLY text-colored accents. Brand-filled buttons retain selected color.
  for(let k=1;k>=0;k-=.025){
   const channels=values.map(v=>Math.round(v*k));
   const h='#'+channels.map(v=>v.toString(16).padStart(2,'0')).join('');
   if(ratio(h,WHITE)>=4.5)return h;
  }
  return DARK;
 }
 function palette(input){
  const brand=hexColor(input);
  const onBrand=ratio(brand,DARK)>=4.5?DARK:(ratio(brand,WHITE)>=4.5?WHITE:'#000000');
  return {brand,onBrand,ink:darkerText(brand),contrast:ratio(brand,onBrand),inkContrast:ratio(darkerText(brand),WHITE)};
 }
 function apply(input){
  const c=palette(input),style=document.documentElement.style;
  style.setProperty('--brand',c.brand);
  style.setProperty('--brand-on',c.onBrand);
  style.setProperty('--brand-ink',c.ink);
  style.setProperty('--brand-accent',c.ink);
  return c;
 }
 root.KiosTapBrand=Object.freeze({palette,apply,ratio,hexColor});
})(globalThis);
