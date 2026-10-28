/* KiosTap session-cookie client. The "cookie-session" UI marker is NOT an access token. */
(()=>{'use strict';
  const marker='cookie-session';
  const names=['ml-cloud-token','mesa-v093-token','kt-platform-token'];
  const getCookie=n=>{
    const prefix=n+'=';
    const part=document.cookie.split(';').map(x=>x.trim()).find(x=>x.startsWith(prefix));
    return part?decodeURIComponent(part.slice(prefix.length)):'';
  };
  try{
    const active=!!getCookie('kt_csrf');
    for(const name of names){
      const value=sessionStorage.getItem(name);
      if(value&&value!==marker) sessionStorage.removeItem(name);
      if(active)sessionStorage.setItem(name,marker);
      else sessionStorage.removeItem(name);
    }
  }catch{}
  const nativeFetch=window.fetch.bind(window);
  window.fetch=(input,init={})=>{
    const url=new URL(typeof input==='string'?input:input.url,location.href);
    if(url.origin!==location.origin || !url.pathname.startsWith('/api/'))return nativeFetch(input,init);
    const headers=new Headers(input instanceof Request?input.headers:undefined);
    if(init.headers)new Headers(init.headers).forEach((value,key)=>headers.set(key,value));
    // Credentials are cookies, not readable Bearer secrets.
    headers.delete('Authorization');
    const method=(init.method||(input instanceof Request?input.method:'GET')).toUpperCase();
    if(['POST','PUT','PATCH','DELETE'].includes(method)){
      const csrf=getCookie('kt_csrf');
      if(csrf)headers.set('X-CSRF-Token',csrf);
    }
    if(url.pathname==='/api/login'||url.pathname==='/api/register')headers.set('X-KiosTap-Cookie-Auth','1');
    return nativeFetch(input,{...init,headers,credentials:'same-origin'});
  };
})();
