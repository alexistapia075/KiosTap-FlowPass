package com.kiostap.flowpass;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.net.Uri;
import android.net.http.SslError;
import android.os.Bundle;
import android.print.PrintManager;
import android.webkit.*;
import android.view.View;
import android.widget.*;

/** Thin client of the same HTTPS application. No JavaScript/native bridge. */
public final class MainActivity extends Activity {
 private WebView web;
 private Uri origin;
 private android.webkit.ValueCallback<Uri[]> chooser;
 private boolean same(Uri uri) {
  return "https".equals(uri.getScheme()) && origin.getHost().equals(uri.getHost()) && uri.getPort()==-1 && uri.getUserInfo()==null;
 }
 private void external(Uri uri) {
  if ("https".equals(uri.getScheme()) && uri.getUserInfo()==null && ("wa.me".equals(uri.getHost()) || "api.whatsapp.com".equals(uri.getHost()))) {
   try { startActivity(new Intent(Intent.ACTION_VIEW,uri)); } catch (android.content.ActivityNotFoundException e) { Toast.makeText(this,"No hay navegador disponible",Toast.LENGTH_LONG).show(); }
  }
 }
 @Override public void onCreate(Bundle state) {
  super.onCreate(state);
  origin=Uri.parse(getString(com.kiostap.flowpass.R.string.server_origin));
  if (!"https".equals(origin.getScheme()) || origin.getHost()==null || origin.getUserInfo()!=null || origin.getPort()!=-1) { finish(); return; }
  LinearLayout layout=new LinearLayout(this);layout.setOrientation(LinearLayout.VERTICAL);
  layout.setOnApplyWindowInsetsListener((view,insets)->{view.setPadding(insets.getSystemWindowInsetLeft(),insets.getSystemWindowInsetTop(),insets.getSystemWindowInsetRight(),insets.getSystemWindowInsetBottom());return insets;});
  LinearLayout bar=new LinearLayout(this);
  Button reload=new Button(this);reload.setText(R.string.reload);reload.setOnClickListener(v->web.reload());bar.addView(reload);
  Button home=new Button(this);home.setText(R.string.home);home.setOnClickListener(v->web.loadUrl(origin+"/cloud"));bar.addView(home);
  Button print=new Button(this);print.setText(R.string.print);print.setOnClickListener(v->{if(same(Uri.parse(web.getUrl()==null?"":web.getUrl()))){PrintManager manager=(PrintManager)getSystemService(PRINT_SERVICE);manager.print("KiosTap",web.createPrintDocumentAdapter("KiosTap"),null);}});bar.addView(print);
  layout.addView(bar);
  web=new WebView(this);layout.addView(web,new LinearLayout.LayoutParams(-1,0,1));setContentView(layout);
  WebSettings settings=web.getSettings();settings.setUserAgentString(settings.getUserAgentString()+" KiosTapAndroid");settings.setJavaScriptEnabled(true);settings.setDomStorageEnabled(true);
  settings.setAllowFileAccess(false);settings.setAllowContentAccess(false);settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
  settings.setSupportMultipleWindows(true);settings.setJavaScriptCanOpenWindowsAutomatically(false);settings.setMediaPlaybackRequiresUserGesture(true);
  CookieManager.getInstance().setAcceptThirdPartyCookies(web,false);
  web.setWebViewClient(new WebViewClient(){
   @Override public boolean shouldOverrideUrlLoading(WebView view,WebResourceRequest req){if(same(req.getUrl()))return false;if(req.isForMainFrame()&&req.hasGesture())external(req.getUrl());return true;}
   @Override public void onReceivedSslError(WebView view,SslErrorHandler handler,SslError error){handler.cancel();}
   @Override public void onReceivedError(WebView view,WebResourceRequest req,WebResourceError error){if(req.isForMainFrame())Toast.makeText(MainActivity.this,"Sin respuesta. Comprueba la conexión y recarga; verifica los envíos pendientes antes de repetirlos.",Toast.LENGTH_LONG).show();}
  });
  web.setDownloadListener((url,userAgent,contentDisposition,mimeType,length)->{
   Uri uri=Uri.parse(url);if(!same(uri))return;
   if(android.os.Build.VERSION.SDK_INT<29){Toast.makeText(this,"Para descargar reportes en este dispositivo, abre el sitio en el navegador e inicia sesión.",Toast.LENGTH_LONG).show();return;}
   new AlertDialog.Builder(this).setMessage("¿Guardar este archivo en Descargas?").setPositiveButton("Guardar",(d,w)->{
    android.app.DownloadManager.Request request=new android.app.DownloadManager.Request(uri);
    String cookies=CookieManager.getInstance().getCookie(url);if(cookies!=null)request.addRequestHeader("Cookie",cookies);
    request.addRequestHeader("User-Agent",userAgent);request.setMimeType(mimeType);
    String filename=URLUtil.guessFileName(url,contentDisposition,mimeType).replaceAll("[^A-Za-z0-9._-]","_");
    request.setDestinationInExternalPublicDir(android.os.Environment.DIRECTORY_DOWNLOADS,"KiosTap-"+System.currentTimeMillis()+"-"+filename);
    request.setNotificationVisibility(android.app.DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
    try{((android.app.DownloadManager)getSystemService(DOWNLOAD_SERVICE)).enqueue(request);}catch(RuntimeException e){Toast.makeText(this,"No se pudo guardar el archivo.",Toast.LENGTH_LONG).show();}
   }).setNegativeButton("Cancelar",null).show();
  });
  web.setWebChromeClient(new WebChromeClient(){
   @Override public boolean onShowFileChooser(WebView view,android.webkit.ValueCallback<Uri[]> callback,FileChooserParams params){
    if(chooser!=null)chooser.onReceiveValue(null);chooser=callback;
    Intent pick=new Intent(Intent.ACTION_OPEN_DOCUMENT);pick.addCategory(Intent.CATEGORY_OPENABLE);pick.setType("image/*");
    try{startActivityForResult(pick,41);}catch(android.content.ActivityNotFoundException e){chooser.onReceiveValue(null);chooser=null;}return true;
   }
   @Override public void onPermissionRequest(PermissionRequest request){request.deny();}
   @Override public boolean onCreateWindow(WebView view,boolean isDialog,boolean isUserGesture,android.os.Message resultMsg){
    if(!isUserGesture)return false;
    WebView popup=new WebView(MainActivity.this);
    popup.setWebViewClient(new WebViewClient(){@Override public boolean shouldOverrideUrlLoading(WebView view,WebResourceRequest request){Uri uri=request.getUrl();if(same(uri))web.loadUrl(uri.toString());else external(uri);popup.destroy();return true;}});
    ((WebView.WebViewTransport)resultMsg.obj).setWebView(popup);resultMsg.sendToTarget();return true;
   }
   @Override public boolean onJsAlert(WebView view,String url,String message,JsResult result){new AlertDialog.Builder(MainActivity.this).setMessage(message).setPositiveButton("Aceptar",(d,w)->result.confirm()).setOnCancelListener(d->result.cancel()).show();return true;}
   @Override public boolean onJsConfirm(WebView view,String url,String message,JsResult result){new AlertDialog.Builder(MainActivity.this).setMessage(message).setPositiveButton("Aceptar",(d,w)->result.confirm()).setNegativeButton("Cancelar",(d,w)->result.cancel()).setOnCancelListener(d->result.cancel()).show();return true;}
  });
  web.loadUrl(origin+"/cloud");
 }
 @Override protected void onActivityResult(int request,int result,Intent data){super.onActivityResult(request,result,data);if(request==41&&chooser!=null){Uri uri=result==RESULT_OK&&data!=null?data.getData():null;chooser.onReceiveValue(uri!=null&&"content".equals(uri.getScheme())?new Uri[]{uri}:null);chooser=null;}}
 @Override public void onBackPressed(){if(web.canGoBack())web.goBack();else super.onBackPressed();}
 @Override protected void onPause(){super.onPause();CookieManager.getInstance().flush();}
 @Override protected void onDestroy(){if(chooser!=null){chooser.onReceiveValue(null);chooser=null;}if(web!=null){web.stopLoading();web.destroy();}super.onDestroy();}
}
