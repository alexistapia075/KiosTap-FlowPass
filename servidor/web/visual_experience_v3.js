/* KiosTap × FlowPass — Visual Experience V3. Presentation only. */
(()=>{'use strict';
  const root=document.documentElement;
  const body=document.body;
  if(!body || !body.hasAttribute('data-kt-surface')) return;
  // V46: admin panels have their own contrast and semantic controls.
  // Repainting company/plan buttons with global green glass hid their text in Safari.
  // Keep the global glass enhancer for operator, booking and customer screens only.
  if(body.dataset.ktSurface==='business-control'||body.dataset.ktSurface==='customer-order') return;
  // Customer screens already use bespoke, high-contrast glass controls (V51).
  const dark=(body.dataset.ktSurface||'').startsWith('flowpass');
  const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
  const targets='button,.btn,.button,[role="button"],a.btn,a.button,.cloud-pill,.pick,.slot,.date-pick';
  const semantic={
    success:[22,128,99], info:[49,105,186], warning:[185,123,34],danger:[176,62,81],
    neutral:dark?[42,87,85]:[220,236,228]
  };
  const parseColor=s=>{
    if(!s)return null;
    s=s.trim();
    let m=s.match(/^#([0-9a-f]{3}|[0-9a-f]{6})$/i);
    if(m){let h=m[1];if(h.length===3)h=[...h].map(x=>x+x).join('');return [0,2,4].map(i=>parseInt(h.slice(i,i+2),16));}
    m=s.match(/^rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)/i);
    if(m && !(/rgba/i.test(s)&& /[,\s]0\s*\)/.test(s)))return m.slice(1,4).map(Number);
    return null;
  };
  const matchTone=el=>{
    const label=[el.className?.baseVal||el.className||'', el.getAttribute('data-action'),el.getAttribute('data-op'),el.getAttribute('aria-label')].join(' ').toLowerCase();
    if(/\bred\b|danger|destruct|remove|delete|eliminar|borrar|anular|refund|devoluci[oó]n/.test(label))return 'danger';
    if(/warning|warn|alert|amber/.test(label))return 'warning';
    if(/info|blue/.test(label))return 'info';
    if(/secondary|outline|ghost|light|nav|side|close|back|cancel/.test(label))return 'neutral';
    if(/success|primary|confirm|save|pagar|checkout|btn-main|add|create/.test(label))return 'success';
    return '';
  };
  const hasNeutral=el=>{
    const c=String(el.className?.baseVal||el.className||'').toLowerCase();
    return /(?:^|\s)(?:nav-btn|nav-button|side-link|cloud-pill|secondary|ghost|btn-light|btn-outline|icon-button)(?:\s|$)/.test(c)
       || !!el.closest('.nav,.sidebar,.side,.side-nav');
  };
  const apply=el=>{
    // Simple V32 owns its cards' readable ink and translucent backgrounds.
    // The global glass enhancer previously painted pale task buttons white-on-white.
    if(el.closest('.kt32-home,#fp34-dashboard,.fp36-ready-state,.fp36-extras,.fp36-cash-more,.fp36-review,.kt38-auth-page,.quick-category-row,.mobile-bottom,.kt39-sound-slot,.kt49-menu-tools,.kt49-no-match'))return;
    if(el.dataset.ktV3 === '1')return;
    if(el.closest('[hidden],[aria-hidden="true"]') && !el.matches('.kt-mobile-cart')) return;
    // Read the original theme before applying glass: do not turn blue/red/orange actions green.
    const style=getComputedStyle(el);
    const rgbBg=parseColor(style.backgroundColor);
    const brand=parseColor(getComputedStyle(body).getPropertyValue('--brand'))||parseColor(getComputedStyle(root).getPropertyValue('--brand'));
    let tone=el.dataset.ktGlass||matchTone(el);
    if(!tone) tone=hasNeutral(el)?'neutral':'success';
    // Prefer a visible original solid background; skip almost-white/near-black surfaces.
    let rgb=semantic[tone];
    if(tone!=='neutral' && rgbBg && Math.max(...rgbBg)-Math.min(...rgbBg)>26 && Math.max(...rgbBg)<247 && Math.min(...rgbBg)>16)rgb=rgbBg;
    else if(tone==='success' && brand)rgb=brand;
    const lum=(rgb[0]*.2126+rgb[1]*.7152+rgb[2]*.0722)/255;
    // Keep text readable: preserve inherited dark labels on neutrals.
    const ink=tone==='neutral'?(dark?'#f2fff9':'#143d32'):(lum>.68?'#192b25':'#fff');
    el.style.setProperty('--kt-v3-rgb',rgb.join(','));
    el.style.setProperty('--kt-v3-ink',ink);
    el.dataset.ktGlass=tone;
    el.dataset.ktV3='1';
    el.classList.add('kt-glass');
  };
  const decorate=node=>{
    if(!(node instanceof Element))return;
    if(node.matches(targets))apply(node);
    node.querySelectorAll(targets).forEach(apply);
  };
  decorate(body);
  let pending=new Set(), frame=0;
  const observer=new MutationObserver(records=>{
    for(const record of records)for(const n of record.addedNodes)if(n.nodeType===1)pending.add(n);
    if(!pending.size||frame)return;
    frame=requestAnimationFrame(()=>{frame=0;const batch=[...pending];pending.clear();batch.forEach(decorate);});
  });
  observer.observe(body,{childList:true,subtree:true});
  // Transiciones sin retrasar navegación ni reconstruir vistas: observar nodos nuevos.
  let viewFrame=0;
  const viewObserver=new MutationObserver(records=>{
    let changed=false;
    for(const rec of records) {
      if(rec.type==='childList'&&rec.addedNodes.length&&
        (rec.target.id==='screen'||rec.target.id==='view'||rec.target.id==='app')) changed=true;
    }
    if(!changed||reduced||viewFrame)return;
    viewFrame=requestAnimationFrame(()=>{
      viewFrame=0;
      const view=document.querySelector('#screen,#view,#app .content,#app main');
      if(!view||view.matches('[hidden]'))return;
      view.classList.remove('kt-v3-enter');
      requestAnimationFrame(()=>view.classList.add('kt-v3-enter'));
    });
  });
  viewObserver.observe(body,{childList:true,subtree:true});

})();
