"""Test real OSM model tiles and the styled facade shader without token or network calls."""
from playwright.sync_api import sync_playwright
import os,sys,time,subprocess
server=subprocess.Popen([sys.executable,'-m','uvicorn','app.api:app','--host','127.0.0.1','--port','8772'],stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
try:
 time.sleep(1.2)
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM') or None,headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-gpu-sandbox'])
  page=b.new_page(viewport={'width':1440,'height':900},device_scale_factor=1)
  page.on('console',lambda msg: print('console',msg.type,msg.text[:1000],flush=True) if msg.type=='error' else None)
  page.on('pageerror',lambda e:print('pageerror',str(e)[:1000],flush=True))
  html='''<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="/static/vendor/cesium/Widgets/widgets.css"><style>body{margin:0}#map{width:100vw;height:100vh}</style><script>window.CESIUM_BASE_URL='/static/vendor/cesium/'</script><script src="/static/vendor/cesium/Cesium.js"></script></head><body><div id="map"></div><script type="module">
import {createModels} from '/static/photo-models.mjs';
const C=window.Cesium;
const viewer=new C.Viewer('map',{globe:false,baseLayer:false,geocoder:false,animation:false,timeline:false,homeButton:false,sceneModePicker:false,baseLayerPicker:false,navigationHelpButton:false,fullscreenButton:false,infoBox:false,selectionIndicator:false,vrButton:false,requestRenderMode:true,maximumRenderTimeChange:Infinity,shouldAnimate:false,showRenderLoopErrors:false,msaaSamples:1});
viewer.scene.backgroundColor=C.Color.fromCssColorString('#13263b');viewer.scene.fog.enabled=false;viewer.scene.renderError.addEventListener((s,e)=>{window.err=String(e);console.error('RENDER',String(e))});
const m=createModels(C,viewer,s=>window.statusMsg=s);
viewer.camera.lookAt(C.Cartesian3.fromDegrees(55.274,25.197,290),new C.HeadingPitchRange(C.Math.toRadians(-25),C.Math.toRadians(-24),1800));viewer.camera.lookAtTransform(C.Matrix4.IDENTITY);
await m.update({lon:55.274,lat:25.197,range:1800});window.ready=true;window.viewer=viewer;window.models=m;
</script></body></html>'''
  page.route('http://127.0.0.1:8772/facade-test',lambda r:r.fulfill(status=200,content_type='text/html',body=html))
  page.route('https://**/*',lambda r:r.abort())
  page.goto('http://127.0.0.1:8772/facade-test')
  page.wait_for_function('window.ready===true || window.err',timeout=25000)
  page.wait_for_timeout(5000)
  print('status',page.evaluate('window.statusMsg'),'error',page.evaluate('window.err'),flush=True)
  assert 'styled OSM model parts' in page.evaluate('window.statusMsg')
  assert page.evaluate('window.err') is None
  page.evaluate('window.models.setStyle(false)')
  page.wait_for_function("window.statusMsg.includes('simple OSM model parts') || window.err",timeout=20000)
  page.wait_for_timeout(2000)
  assert page.evaluate('window.err') is None
  page.evaluate('window.models.setStyle(true)')
  page.wait_for_function("window.statusMsg.includes('styled OSM model parts') || window.err",timeout=20000)
  page.wait_for_timeout(2000)
  assert page.evaluate('window.err') is None
  print('Styled -> Simple -> Styled: PASS',flush=True)
  b.close()
finally:
 server.terminate();server.wait(timeout=10)
