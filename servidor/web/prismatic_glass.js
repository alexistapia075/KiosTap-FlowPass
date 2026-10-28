/* Optical engine based on FATA & Co. Prismatic Crystals: per-lens WebGL SDF, normal gradient,
 * RGB-separated refraction and framebuffer composition. Independent of application state. */
(()=>{'use strict';
const prefersReduced=matchMedia('(prefers-reduced-motion: reduce)');
const VERT='attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}';
const COPY=`precision highp float;uniform sampler2D tex;uniform vec2 res;void main(){gl_FragColor=texture2D(tex,gl_FragCoord.xy/res);}`;
const LENS=`precision highp float;uniform sampler2D tex;uniform vec2 res;
uniform vec2 center,halfsize;uniform float radius,kind,shift,depth;
float sdf(vec2 p){vec2 q=p-center;if(kind>0.5)return length(q)-radius;vec2 d=abs(q)-halfsize+vec2(radius);return length(max(d,0.))+min(max(d.x,d.y),0.)-radius;}
vec3 sampleAt(vec2 p){vec2 uv=vec2(p.x,res.y-p.y)/res;return texture2D(tex,clamp(uv,0.,1.)).rgb;}
void main(){vec2 p=vec2(gl_FragCoord.x,res.y-gl_FragCoord.y);float sd=sdf(p);vec3 bg=sampleAt(p);
if(sd>30.){gl_FragColor=vec4(bg,1.);return;}
float outer=exp(-max(sd,0.)/9.)*.12*(1.-smoothstep(-1.,1.,-sd));bg*=1.-outer;
if(sd>1.2){gl_FragColor=vec4(bg,1.);return;}
vec2 g=vec2(sdf(p+vec2(1.,0.))-sdf(p-vec2(1.,0.)),sdf(p+vec2(0.,1.))-sdf(p-vec2(0.,1.)));
vec2 n=normalize(g+vec2(0.000001));float d=max(-sd,0.);float thick=pow(1.-clamp(d/depth,0.,1.),1.9);
vec2 refr=n*shift*thick;vec2 pivot=center;vec3 c;
c.r=sampleAt(p+refr*.85).r;c.g=sampleAt(p+refr).g;c.b=sampleAt(p+refr*1.20).b;
c=mix(c,vec3(.76,.97,1.),.055)+vec3(.025,.035,.045);
float lit=max(dot(n,normalize(vec2(-.63,-.78))),0.);
float shade=max(dot(n,normalize(vec2(.7,.65))),0.);
c+=vec3(.20,.23,.25)*exp(-d/8.)*pow(lit,3.);
c-=vec3(.05,.08,.07)*exp(-d/13.)*pow(shade,2.);
float edge=exp(-d/3.0);c+=vec3(.09,.18,.21)*edge;
// spectral rainbow split at the optical rim
c+=vec3(.23,.045,.02)*exp(-pow((d-1.6)/2.3,2.))*lit;
c+=vec3(.04,.17,.10)*exp(-pow((d-3.4)/2.1,2.))*lit;
c+=vec3(.03,.10,.24)*exp(-pow((d-5.4)/2.3,2.))*lit;
float mask=1.-smoothstep(-.7,1.5,sd);
gl_FragColor=vec4(mix(bg,clamp(c,0.,1.),mask),1.);
}`;
function compiled(gl,type,src){let sh=gl.createShader(type);gl.shaderSource(sh,src);gl.compileShader(sh);if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(sh));return sh}
function program(gl,frag){let p=gl.createProgram();gl.attachShader(p,compiled(gl,gl.VERTEX_SHADER,VERT));gl.attachShader(p,compiled(gl,gl.FRAGMENT_SHADER,frag));gl.bindAttribLocation(p,0,'a');gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error('Shader link failed');return p}
function shaderTexture(gl){let t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);return t}
class Prism{
constructor(host){this.host=host;this.theme=host.dataset.prismTheme||(host.classList.contains('auth-promo')?'kiostap':'flowpass');host.dataset.prismTheme=this.theme;this.stage=document.createElement('div');this.stage.className='prism-stage';this.canvas=document.createElement('canvas');this.canvas.setAttribute('aria-hidden','true');this.stage.append(this.canvas);host.prepend(this.stage);host.classList.add('prism-host');this.reduce=prefersReduced.matches;this.visible=true;this.pointer=[.83,.44];this.target=[.83,.44];this.last=0;this.active=false;
try{this.gl=this.canvas.getContext('webgl',{alpha:false,antialias:false,preserveDrawingBuffer:false,powerPreference:'low-power'});if(!this.gl)throw Error('WebGL unavailable');this.setup()}catch(e){this.stage.classList.add('prism-fallback');this.canvas.remove();return;}
this.onPointer=e=>{const r=host.getBoundingClientRect();this.target=[Math.max(.08,Math.min(.94,(e.clientX-r.left)/r.width)),Math.max(.11,Math.min(.89,(e.clientY-r.top)/r.height))];this.active=true;};
this.onLeave=()=>{this.active=false};host.addEventListener('pointermove',this.onPointer,{passive:true});host.addEventListener('pointerleave',this.onLeave);
this.resizeObserver=typeof ResizeObserver==='function'?new ResizeObserver(()=>{this.resize();this.paint(performance.now())}):null;this.resizeObserver?.observe(host);
this.intersectionObserver=typeof IntersectionObserver==='function'?new IntersectionObserver(entries=>{this.visible=entries[0]?.isIntersecting??true}):null;this.intersectionObserver?.observe(host);
this.resize();this.paint(0);if(!this.reduce)this.loop=requestAnimationFrame(t=>this.frame(t));}
setup(){let g=this.gl;this.copy=program(g,COPY);this.lens=program(g,LENS);let b=g.createBuffer();g.bindBuffer(g.ARRAY_BUFFER,b);g.bufferData(g.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,1,1]),g.STATIC_DRAW);g.enableVertexAttribArray(0);g.vertexAttribPointer(0,2,g.FLOAT,false,0,0);
this.scene=document.createElement('canvas');this.base=shaderTexture(g);this.bufs=[0,1].map(()=>({texture:shaderTexture(g),fbo:g.createFramebuffer()}));}
resize(){const rect=this.host.getBoundingClientRect();if(rect.width<10||rect.height<10)return;let scale=Math.min(devicePixelRatio||1,1.45),W=Math.round(rect.width*scale),H=Math.round(rect.height*scale);if(W>1450){H=Math.round(H*1450/W);W=1450;}if(W===this.w&&H===this.h)return;this.w=W;this.h=H;this.canvas.width=W;this.canvas.height=H;const g=this.gl;this.scene.width=W;this.scene.height=H;
for(const obj of this.bufs){g.bindTexture(g.TEXTURE_2D,obj.texture);g.texImage2D(g.TEXTURE_2D,0,g.RGBA,W,H,0,g.RGBA,g.UNSIGNED_BYTE,null);g.bindFramebuffer(g.FRAMEBUFFER,obj.fbo);g.framebufferTexture2D(g.FRAMEBUFFER,g.COLOR_ATTACHMENT0,g.TEXTURE_2D,obj.texture,0);}g.bindFramebuffer(g.FRAMEBUFFER,null);this.drawBackground();}
drawBackground(){const c=this.scene,x=c.getContext('2d'),w=c.width,h=c.height;if(!w||!h)return;let t=this.theme,booking=t==='booking',kt=t==='kiostap';const base=booking?['#effcfa','#d7f4f9']:kt?['#153729','#28634f']:['#0c2832','#1b5c5e'];let bg=x.createLinearGradient(0,0,w,h);bg.addColorStop(0,base[0]);bg.addColorStop(1,base[1]);x.fillStyle=bg;x.fillRect(0,0,w,h);
const orb=(cx,cy,rad,col)=>{let r=x.createRadialGradient(cx,cy,2,cx,cy,rad);r.addColorStop(0,col);r.addColorStop(1,'#00000000');x.fillStyle=r;x.fillRect(cx-rad,cy-rad,rad*2,rad*2)};
orb(w*.83,h*.16,w*.42,booking?'#52e9d45d':kt?'#7cf2c74e':'#35cba46b');orb(w*.70,h*.91,w*.41,booking?'#93bbff7d':'#3d90dc50');
x.strokeStyle=booking?'#118e8e17':'#c8ffff11';x.lineWidth=1;for(let j=0;j<10;j++){const xx=w*(.47+j*.06);x.beginPath();x.moveTo(xx,0);x.lineTo(xx,h);x.stroke();}for(let j=0;j<6;j++){const yy=h*(j+.4)/5;x.beginPath();x.moveTo(w*.45,yy);x.lineTo(w,yy);x.stroke();}
x.font=`900 ${Math.round(h*.56)}px -apple-system,system-ui,sans-serif`;x.textAlign='center';x.fillStyle=booking?'#159b9d13':'#a0ffee18';x.fillText(kt?'K':booking?'◉':'F',w*.84,h*.73);
x.textAlign='left';x.font=`800 ${Math.round(h*.052)}px system-ui,sans-serif`;x.fillStyle=booking?'#1a7e869a':'#d3fffdb3';x.fillText(kt?'KIOSTAP / CONTROL':booking?'RESERVAS / FLOWPASS':'FLOWPASS / LIVE',w*.60,h*.26);
const xs=w*.64,ys=h*.49;for(let i=0;i<5;i++){const bh=h*(.12+.1*Math.sin(i*.7+.1)+i*.023);x.fillStyle=i===3?(kt?'#92efb799':'#83fbd499'):(booking?'#269da944':'#ccffff55');x.fillRect(xs+i*w*.055,ys+h*.18-bh,w*.029,bh);}
x.lineWidth=Math.max(1,w*.0015);x.strokeStyle=booking?'#23899e75':'#bcffeda8';x.beginPath();for(let i=0;i<=45;i++){let px=w*(.61+i*.006),py=h*(.74-.07*Math.sin(i*.25)-i*.001);i?x.lineTo(px,py):x.moveTo(px,py)}x.stroke();
let g=this.gl;g.bindTexture(g.TEXTURE_2D,this.base);g.pixelStorei(g.UNPACK_FLIP_Y_WEBGL,true);g.texImage2D(g.TEXTURE_2D,0,g.RGBA,g.RGBA,g.UNSIGNED_BYTE,c);g.pixelStorei(g.UNPACK_FLIP_Y_WEBGL,false);
}
paint(time){if(!this.w||!this.h||!this.gl)return;const g=this.gl,w=this.w,h=this.h,slow=time*.001;let pointer=this.pointer;
if(!this.reduce){if(!this.active){this.target[0]=.83+Math.sin(slow*.34)*.055;this.target[1]=.37+Math.cos(slow*.41)*.07;}pointer[0]+=(this.target[0]-pointer[0])*.055;pointer[1]+=(this.target[1]-pointer[1])*.055;}
const lenses=[{center:[w*.81,h*.54],halfsize:[w*.178,h*.31],radius:Math.min(w,h)*.10,kind:0,shift:Math.min(w,h)*.095,depth:Math.min(w,h)*.22},
{center:[w*pointer[0],h*pointer[1]],halfsize:[0,0],radius:Math.min(w,h)*.17,kind:1,shift:Math.min(w,h)*.095,depth:Math.min(w,h)*.13}];
const run=(p,src,out,args)=>{g.bindFramebuffer(g.FRAMEBUFFER,out);g.viewport(0,0,w,h);g.useProgram(p);g.activeTexture(g.TEXTURE0);g.bindTexture(g.TEXTURE_2D,src);g.uniform1i(g.getUniformLocation(p,'tex'),0);g.uniform2f(g.getUniformLocation(p,'res'),w,h);if(args)for(const [k,v] of Object.entries(args)){let loc=g.getUniformLocation(p,k);if(Array.isArray(v))g.uniform2fv(loc,v);else g.uniform1f(loc,v)}g.drawArrays(g.TRIANGLE_STRIP,0,4)};
run(this.copy,this.base,this.bufs[0].fbo);let src=this.bufs[0].texture;for(let i=0;i<lenses.length;i++){const l=lenses[i],last=i===lenses.length-1;run(this.lens,src,last?null:this.bufs[1].fbo,l);if(!last)src=this.bufs[1].texture;}
}
destroy(){cancelAnimationFrame(this.loop);this.resizeObserver?.disconnect();this.intersectionObserver?.disconnect();this.host.removeEventListener('pointermove',this.onPointer);this.host.removeEventListener('pointerleave',this.onLeave);this.gl?.getExtension('WEBGL_lose_context')?.loseContext();}
frame(t){if(document.documentElement.dataset.glassQuality==='light'||document.hidden){this.loop=requestAnimationFrame(v=>this.frame(v));return}if(this.visible&&t-this.last>(innerWidth<600?49:34)){this.last=t;this.paint(t)}this.loop=requestAnimationFrame(v=>this.frame(v))}
}
const activePrisms=new Set();
function init(){for(const prism of activePrisms){if(!prism.host.isConnected){prism.destroy();activePrisms.delete(prism);}}const nodes=document.querySelectorAll('.fp-hero:not(.prism-host),.fp-intro:not(.prism-host),.top[data-prism-theme]:not(.prism-host),.auth-promo:not(.prism-host),.hero[data-prism-theme]:not(.prism-host)');nodes.forEach(el=>activePrisms.add(new Prism(el)));}
let pending=false;function refresh(){if(pending)return;pending=true;requestAnimationFrame(()=>{pending=false;init()})}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',refresh);else refresh();
// App renders panes after initial load; observe just for new hero nodes, never regenerate canvases.
const obs=new MutationObserver(refresh);obs.observe(document.documentElement,{childList:true,subtree:true});
})();
