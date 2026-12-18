import {Map as CityMap, NavigationControl, Popup, setWorkerUrl} from './vendor/maplibre-gl.mjs';
setWorkerUrl(new URL('./vendor/maplibre-gl-worker.mjs',import.meta.url).href);
export function createOfflineMap(el,{initial,views,data,metric,selected,esc,num,aed,onPick,onStatus}){
 let dead=false,ready=false,map=null,popup=null,all=data.buildings||[],byId=new Map(all.map(b=>[b.osm_id,b])),knownIds=new Set(),overlay=true,active=selected;
 const sourceAttribution='© OpenStreetMap contributors · Geofabrik | DLD transactions';
 const origin=location.origin;
 const COLOR=['case',['boolean',['feature-state','selected'],false],'#ffd482',['interpolate',['linear'],['coalesce',['feature-state','heat'],-1],-1,'#3b5067',0,'#245c82',.32,'#20a0af',.68,'#37d6be',1,'#ffd075']];
 const style={
    version:8,
    name:'Dubai city intelligence',
    light:{anchor:'viewport',color:'#fff5e8',intensity:0.42,position:[1.25,225,48]},
    sources:{
      context:{type:'vector',tiles:[origin+'/api/city/tiles/context/{z}/{x}/{y}.pbf'],minzoom:10,maxzoom:12,attribution:sourceAttribution},
      buildings:{type:'vector',tiles:[origin+'/api/city/tiles/buildings/{z}/{x}/{y}.pbf'],minzoom:13,maxzoom:14,promoteId:{building:'osm_id'},attribution:'© OpenStreetMap contributors'},
      community:{type:'geojson',data:'/static/dubai_communities.geojson',attribution:'Community boundaries: Dubai Municipality GIS repository'}
    },
    layers:[
     {id:'sea',type:'background',paint:{'background-color':'#102c41'}},
     {id:'community-base',type:'fill',source:'community',paint:{'fill-color':'#243343','fill-opacity':0.66}},
     {id:'land',type:'fill',source:'context','source-layer':'land',paint:{'fill-color':'#222f3d'}},
     {id:'green',type:'fill',source:'context','source-layer':'green',paint:{'fill-color':'#23473e','fill-opacity':.88}},
     {id:'water',type:'fill',source:'context','source-layer':'water',paint:{'fill-color':'#0e3b53','fill-opacity':1}},
     {id:'coastline',type:'line',source:'context','source-layer':'coast',paint:{'line-color':'#426977','line-width':1}},
     {id:'community-line',type:'line',source:'community',maxzoom:14.5,paint:{'line-color':'#496479','line-width':.8,'line-opacity':.65}},
     {id:'street-case',type:'line',source:'context','source-layer':'road',layout:{'line-cap':'round','line-join':'round'},paint:{'line-color':'#152230','line-width':['interpolate',['linear'],['zoom'],10,0.7,13,2.2,17,7.5]}},
     {id:'street',type:'line',source:'context','source-layer':'road',layout:{'line-cap':'round','line-join':'round'},paint:{'line-color':['match',['get','class'],['motorway','trunk','primary','motorway_link','trunk_link','primary_link'],'#ae855b',['secondary','secondary_link'],'#8490a0','#506171'],'line-width':['interpolate',['linear'],['zoom'],10,0.4,13,1.25,17,4.8],'line-opacity':.95}},
     {id:'footprint',type:'fill',source:'buildings','source-layer':'building',minzoom:13,paint:{'fill-color':COLOR,'fill-outline-color':'#253a4b','fill-opacity':.96}},
     {id:'actual-buildings',type:'fill-extrusion',source:'buildings','source-layer':'building',minzoom:13,filter:['>',['get','height'],0],paint:{'fill-extrusion-height':['get','height'],'fill-extrusion-base':['coalesce',['get','base'],0],'fill-extrusion-color':COLOR,'fill-extrusion-vertical-gradient':true,'fill-extrusion-opacity':1}}
    ]
 };

 map=new CityMap({container:el,style,...initial,antialias:true,maxPitch:75,minZoom:10,maxZoom:19.5,maxBounds:[[54.88,24.71],[55.74,25.48]],canvasContextAttributes:{antialias:true},attributionControl:{compact:true},cooperativeGestures:false});
 map.addControl(new NavigationControl({visualizePitch:true}),'bottom-right');
 const setHeat=()=>{
    if(dead||!ready||!map.getSource('buildings'))return;
    const mx=Math.max(1,...all.map(b=>Math.max(0,Number(b[metric])||0)));
    const next=new Set(all.map(b=>b.osm_id));
    for(const id of knownIds)if(!next.has(id))map.removeFeatureState({source:'buildings',sourceLayer:'building',id});
    for(const b of all)map.setFeatureState({source:'buildings',sourceLayer:'building',id:b.osm_id},{heat:overlay?Math.log1p(Math.max(0,Number(b[metric])||0))/Math.log1p(mx):-1,selected:overlay&&b.osm_id===active});
    knownIds=next;
 };
 const refreshStatus=()=>onStatus(map.getZoom()<13?'Offline map · zoom in to reveal buildings':'Offline geometry · click a building to inspect');
 map.on('load',()=>{if(dead)return;ready=true;setHeat();refreshStatus()});
 map.on('zoomend',()=>{if(!dead&&ready)refreshStatus()});
 map.on('error',()=>{if(!dead)onStatus('Offline geometry could not load a tile. Check the installed atlas.')});
 map.on('mousemove',e=>{if(!ready)return;const fs=map.queryRenderedFeatures(e.point,{layers:['actual-buildings','footprint']});map.getCanvas().style.cursor=fs.length?'pointer':''});
 map.on('click',e=>{if(!ready)return;const fs=map.queryRenderedFeatures(e.point,{layers:['actual-buildings','footprint']});if(fs.length){const p=fs[0].properties;onPick(byId.get(p.osm_id)||null,p)}});
 function select(b,props={},fly=false){
    active=b?.osm_id||props.osm_id||null;popup?.remove();setHeat();
    if(b&&fly)map.flyTo({center:[b.lon,b.lat],zoom:16.1,pitch:62,bearing:map.getBearing(),speed:1.35,maxDuration:1700});
    if(b&&Number.isFinite(b.lon)&&!dead)popup=new Popup({closeButton:true,offset:16,closeOnClick:false}).setLngLat([b.lon,b.lat]).setHTML('<div class="city-pop"><b>'+esc(b.name)+'</b><small>'+num(b.transactions)+' records · '+aed(b.value_aed)+'</small></div>').addTo(map)
 }
 return{
   setData(d){all=d.buildings||[];byId=new Map(all.map(b=>[b.osm_id,b]));setHeat()},
   setMetric(m){metric=m;setHeat()},
   setOverlay(show){overlay=show;setHeat()},
   select,
   flyView(v){map.flyTo({...v,duration:1100})},
   topDown(on){map.easeTo({pitch:on?0:59,duration:650})},
   reset(){active=null;popup?.remove();setHeat();map.flyTo({...initial,duration:900})},
   resize(){map.resize()},
   dispose(){dead=true;popup?.remove();map.remove()}
 };
}
