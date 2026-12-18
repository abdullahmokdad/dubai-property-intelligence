/* Licensed, live Google Photorealistic 3D Tiles via the official CesiumJS renderer.
   Own-data DLD overlays are linked only to the existing OSM/DLD crosswalk. */
import {createModels} from './photo-models.mjs';
let cesiumLoad;
function loadCesium(){
 if(window.Cesium)return Promise.resolve(window.Cesium);
 if(!cesiumLoad)cesiumLoad=new Promise((resolve,reject)=>{
   window.CESIUM_BASE_URL='/static/vendor/cesium/';
   if(!document.querySelector('link[data-cesium-css]')){
      const css=document.createElement('link');css.rel='stylesheet';css.href='/static/vendor/cesium/Widgets/widgets.css';css.dataset.cesiumCss='1';document.head.append(css)
   }
   const s=document.createElement('script');s.src='/static/vendor/cesium/Cesium.js';
   s.onload=()=>window.Cesium?resolve(window.Cesium):reject(new Error('Cesium initialization failed'));
   s.onerror=()=>{s.remove();cesiumLoad=null;reject(new Error('Cesium library unavailable'))};document.head.append(s);
 });
 return cesiumLoad;
}
const validBuilding=b=>Number.isFinite(Number(b.lon))&&Number.isFinite(Number(b.lat))&&b.lon!=null&&b.lat!=null;
const mapColors=['#245c82','#20a0af','#37d6be','#ffd075'];
const mapAnchors=[0,.32,.68,1];
function distanceKm(lon,lat,b){const dx=(Number(b.lon)-lon)*111.32*Math.cos(lat*Math.PI/180),dy=(Number(b.lat)-lat)*110.57;return Math.hypot(dx,dy)}
function safeStatus(e){
 const n=e?.statusCode||e?.status||e?.response?.status;
 if(n===401||n===403)return 'Photorealistic access denied or token expired.';
 if(n===429)return 'Photorealistic quota or request limit reached.';
 return 'Photorealistic service unavailable or internet/WebGL could not load it.';
}
export async function createPhotoMap(el,opt){
 const {isCurrent,onStatus,onFail,onPick,onMarkerCount,initial}=opt;
 let C,viewer,tiles,models,handler,timeout,stopMoves,stopLoaded,stopFailure,stopAll,dead=false,loaded=false,failed=0;
 let all=(opt.data.buildings||[]).filter(validBuilding),metric=opt.metric,active=opt.selected,overlay=opt.overlay,quality=opt.quality||'balanced';
 let positions=new Map(),lastVisible=[],busy=false,currentView=initial,top=false,selectedLabel=null;
 function alive(){return !dead&&isCurrent()}
 function dispose(){
   if(dead)return;dead=true;window.removeEventListener('offline',offlineEvent);clearTimeout(timeout);stopMoves?.();stopLoaded?.();stopFailure?.();stopAll?.();
   models?.dispose();if(handler&&!handler.isDestroyed())handler.destroy();if(viewer&&!viewer.isDestroyed())viewer.destroy();viewer=null;
 }
 function fail(message){if(alive()){dispose();onFail(message)}}
 opt.registerCleanup?.(dispose);
 try{
    onStatus('Connecting to Google Photorealistic 3D Tiles…');
    C=await loadCesium();if(!alive())return null;
    const r=await fetch('/api/city/photo-token',{method:'POST',headers:{'X-DPI-Local-Map':'1'},cache:'no-store',credentials:'same-origin'});
    if(!r.ok){const e=new Error('local token unavailable');e.status=r.status;throw e}
    const {token}=await r.json();if(!token)throw new Error('Missing local token');if(!alive())return null;
    C.Ion.defaultAccessToken=token;
    viewer=new C.Viewer(el,{globe:false,baseLayer:false,geocoder:false,animation:false,timeline:false,homeButton:false,sceneModePicker:false,baseLayerPicker:false,navigationHelpButton:false,fullscreenButton:false,infoBox:false,selectionIndicator:false,vrButton:false,requestRenderMode:true,maximumRenderTimeChange:Infinity,shouldAnimate:false,showRenderLoopErrors:false,msaaSamples:1});
    viewer.scene.backgroundColor=C.Color.fromCssColorString('#13263b');
    if(viewer.scene.skyAtmosphere)viewer.scene.skyAtmosphere.show=true;
    viewer.scene.fog.enabled=false;
    models=createModels(C,viewer,opt.onModels);models.setStyle(opt.styled!==false);models.setEnabled(opt.models!==false);
    viewer.scene.screenSpaceCameraController.minimumZoomDistance=40;
    viewer.scene.screenSpaceCameraController.maximumZoomDistance=35000;
    viewer.scene.screenSpaceCameraController.enableCollisionDetection=true;
    // The Google mesh has no reliable per-building identifiers. The data layer is independent.
    const options={maximumScreenSpaceError:quality==='high'?10:20,cacheBytes:128*1024*1024,maximumCacheOverflowBytes:128*1024*1024,enableCollision:true,showCreditsOnScreen:true,dynamicScreenSpaceError:true,cullRequestsWhileMoving:true};
    setCamera(initial,false);
    timeout=setTimeout(()=>fail('Photorealistic tiles did not load in time. The offline atlas remains available.'),45000);
    tiles=await C.createGooglePhotorealistic3DTileset({onlyUsingWithGoogleGeocoder:true},options);
    if(!alive()){if(!tiles.isDestroyed())tiles.destroy();dispose();return null}
    tiles.showCreditsOnScreen=true;viewer.scene.primitives.add(tiles);
    stopLoaded=tiles.tileLoad.addEventListener(()=>{if(!alive())return;if(!loaded){loaded=true;clearTimeout(timeout);onStatus('Live Google imagery · streaming visible tiles');refreshMarkers();models.update(viewCenter())}});
    stopAll=tiles.allTilesLoaded.addEventListener(()=>{if(alive()&&loaded){onStatus('Live Google imagery · select a DLD marker');viewer.scene.requestRender()}});
    stopFailure=tiles.tileFailed.addEventListener(err=>{
      if(!alive())return;failed++;
      if(!loaded&&failed>=3)fail(safeStatus(err));
      else if(loaded&&failed>=5)onStatus('Some photorealistic tiles failed. Switch to offline mode if needed.');
    });
    viewer.scene.renderError.addEventListener(()=>fail('3D rendering failed. The lighter offline atlas is available.'));
    stopMoves=viewer.camera.moveEnd.addEventListener(()=>{if(alive()){refreshMarkers();if(loaded)models.update(viewCenter());viewer.scene.requestRender()}});
    handler=new C.ScreenSpaceEventHandler(viewer.scene.canvas);
    handler.setInputAction(e=>{
       if(!alive())return;const hit=viewer.scene.pick(e.position),id=hit?.id;
       if(id&&typeof id.id==='string'&&id.id.startsWith('dld:')){
          const b=all.find(x=>x.osm_id===id.id.slice(4));if(b)onPick(b,{})
       }
    },C.ScreenSpaceEventType.LEFT_CLICK);
    handler.setInputAction(e=>{
       if(!alive())return;const hit=viewer.scene.pick(e.endPosition);
       viewer.scene.canvas.style.cursor=hit?.id?.id?.startsWith?.('dld:')?'pointer':'grab';
    },C.ScreenSpaceEventType.MOUSE_MOVE);
    window.addEventListener('offline',offlineEvent);
    refreshMarkers();viewer.scene.requestRender();
    return {setData(d){all=(d.buildings||[]).filter(validBuilding);refreshMarkers(true)},setMetric(m){metric=m;refreshMarkers(true)},setOverlay(show){overlay=show;refreshMarkers(true)},
      setModels(show){models.setEnabled(show)},setFacade(show){models.setStyle(show)},setQuality(q){quality=q;if(tiles&&!tiles.isDestroyed())tiles.maximumScreenSpaceError=q==='high'?10:20;viewer?.scene.requestRender()},
      select(b,props={},fly=false){active=b?.osm_id||null;if(b&&fly){const h=Math.max(0,Math.min(828,Number(b.height)||0));setCamera({center:[b.lon,b.lat],zoom:16,pitch:62,bearing:currentView.bearing||-30,photoHeight:h,photoRange:Math.max(650,h*2.2)},true)}refreshMarkers(true)},
      flyView(v){setCamera(v,true)},topDown(on){top=on;const center=viewCenter();setCamera({...currentView,center:[center.lon,center.lat],photoRange:Math.max(400,center.range),pitch:on?0:58},true)},
      reset(){active=null;top=false;setCamera(initial,true);refreshMarkers(true)},resize(){if(viewer&&!viewer.isDestroyed()){viewer.resize();viewer.scene.requestRender()}},dispose(){window.removeEventListener('offline',offlineEvent);dispose()}};
 }catch(e){if(alive()){const m=safeStatus(e);dispose();onFail(m)}else dispose();return null}
 function offlineEvent(){fail('Internet connection lost. Switched to the offline atlas.')}
 function setCamera(v,animate=true){
   if(!viewer||viewer.isDestroyed())return;
   currentView=v;top=(v.pitch||0)<5;
   const lon=Number(v.center[0]),lat=Number(v.center[1]),h=(v.photoHeight||0)*.35,range=v.photoRange||Math.max(750,Math.min(24000,2400*2**(15-(v.zoom||15))));
   const center=C.Cartesian3.fromDegrees(lon,lat,h),offset=new C.HeadingPitchRange(C.Math.toRadians(v.bearing||0),C.Math.toRadians(top?-89:-(90-(v.pitch||58))),range);
   if(animate){viewer.camera.flyToBoundingSphere(new C.BoundingSphere(center,0),{offset,duration:1.3,complete:()=>{if(alive()){refreshMarkers();if(loaded)models.update(viewCenter())}}})}
   else{viewer.camera.lookAt(center,offset);viewer.camera.lookAtTransform(C.Matrix4.IDENTITY)}
   viewer.scene.requestRender()
 }
 function viewCenter(){
   const c=viewer.camera,cart=c.positionCartographic;
   const pos=c.pickEllipsoid(new C.Cartesian2(viewer.scene.canvas.clientWidth/2,viewer.scene.canvas.clientHeight/2),C.Ellipsoid.WGS84);
   const ground=pos?C.Cartographic.fromCartesian(pos):cart;
   return {lon:C.Math.toDegrees(ground.longitude),lat:C.Math.toDegrees(ground.latitude),range:pos?C.Cartesian3.distance(c.positionWC,pos):Math.max(500,cart.height*2)}
 }
 function heatColor(b,max){
   const f=Math.log1p(Math.max(0,Number(b[metric])||0))/Math.log1p(max||1);
   if(b.osm_id===active)return C.Color.fromCssColorString('#ffd482');
   let i=0;while(i<mapAnchors.length-2&&f>mapAnchors[i+1])i++;
   return C.Color.lerp(C.Color.fromCssColorString(mapColors[i]),C.Color.fromCssColorString(mapColors[i+1]),Math.max(0,Math.min(1,(f-mapAnchors[i])/(mapAnchors[i+1]-mapAnchors[i]))),new C.Color());
 }
 function refreshMarkers(force=false){
   if(!alive()||!viewer||viewer.isDestroyed()||busy)return;
   busy=true;
   try{
    const center=viewCenter(),radius=Math.max(1.7,Math.min(20,center.range/1000*1.6));
    const max=Math.max(1,...all.map(b=>Number(b[metric])||0));
    const ranked=all.map(b=>({b,d:distanceKm(center.lon,center.lat,b)})).filter(x=>x.d<=radius||x.b.osm_id===active).sort((a,b)=>a.d-b.d);
    const chosen=overlay&&loaded?ranked.slice(0,100).map(x=>x.b):[];
    const selected=overlay&&loaded&&all.find(b=>b.osm_id===active);if(selected&&!chosen.some(b=>b.osm_id===active))chosen.unshift(selected);
    const wanted=new Set(chosen.map(b=>b.osm_id));
    viewer.entities.suspendEvents();
    try{
     for(const [id,e] of positions)if(!wanted.has(id)){viewer.entities.remove(e);positions.delete(id)}
     for(const b of chosen){
      const isSelected=b.osm_id===active, color=heatColor(b,max);
      let e=positions.get(b.osm_id);
      if(!e){e=viewer.entities.add({id:'dld:'+b.osm_id,position:C.Cartesian3.fromDegrees(Number(b.lon),Number(b.lat),5),
        point:{pixelSize:isSelected?16:10,color,outlineColor:C.Color.fromCssColorString('#081c29'),outlineWidth:2,heightReference:C.HeightReference.RELATIVE_TO_3D_TILE,disableDepthTestDistance:Number.POSITIVE_INFINITY},
        label:{text:b.name,show:isSelected,font:'600 13px sans-serif',fillColor:C.Color.WHITE,outlineColor:C.Color.fromCssColorString('#112331'),outlineWidth:3,style:C.LabelStyle.FILL_AND_OUTLINE,showBackground:true,backgroundColor:C.Color.fromCssColorString('#102638').withAlpha(.88),pixelOffset:new C.Cartesian2(0,-22),verticalOrigin:C.VerticalOrigin.BOTTOM,heightReference:C.HeightReference.RELATIVE_TO_3D_TILE,disableDepthTestDistance:Number.POSITIVE_INFINITY}});positions.set(b.osm_id,e)}
      else{e.point.color=color;e.point.pixelSize=isSelected?16:10;e.label.show=isSelected;e.label.text=b.name}
     }
    }finally{viewer.entities.resumeEvents()}
    onMarkerCount(chosen.length,all.length,overlay);
    viewer.scene.requestRender();
   }finally{busy=false}
 }
}
