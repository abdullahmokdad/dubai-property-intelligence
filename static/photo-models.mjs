import {buildArchitecturalPrimitives} from './facade-materials.mjs';
// Optional OSM-only 3D buildings. No imagery or Google-derived geometry is stored.
// Footprints and recorded/floor-derived heights are from the installed OSM atlas.
// Base altitude is approximate (ellipsoid reference, not a surveyed foundation).
const Z=14,N=2**Z;
function tile(lon,lat){return [Math.floor((lon+180)/360*N),Math.floor((1-Math.asinh(Math.tan(lat*Math.PI/180))/Math.PI)/2*N)]}
function distance(lon,lat,p){return Math.hypot((p[0]-lon)*111.32*Math.cos(lat*Math.PI/180),(p[1]-lat)*110.57)}
export function createModels(C,viewer,onStatus){
 let dead=false,enabled=true,styled=true,seq=0,primitives=[],key='',abort=null,last=null;
 const cache=new Map();
 function clearScene(){for(const p of primitives)viewer.scene.primitives.remove(p);primitives=[]}
 function clear(){seq++;abort?.abort();key='';clearScene();viewer.scene.requestRender()}
 async function get(x,y,signal){
   const k=x+'/'+y;if(cache.has(k))return cache.get(k);
   const r=await fetch('/api/city/models/'+k+'.json',{signal});if(!r.ok)throw new Error('OSM models unavailable');const rows=await r.json();
   if(cache.size>=36)cache.delete(cache.keys().next().value);cache.set(k,rows);return rows;
 }
 async function update(center){
   if(dead)return;last=center;
   if(!enabled){onStatus('OSM models off');return}
   if(center.range>8500){if(primitives.length||key)clear();onStatus('Zoom in for OSM models');return}
   const [x,y]=tile(center.lon,center.lat),radius=Math.min(5,Math.max(1.5,center.range/1000*1.35));
   // Round center and range to avoid rebuilding after tiny camera moves.
   const next=[x,y,Math.round(center.lon*170),Math.round(center.lat*170),Math.round(radius)].join('/');
   if(next===key)return;
   key=next;const run=++seq;abort?.abort();abort=new AbortController();onStatus('Loading OSM models…');
   try{
     const d=radius>3.5?2:1,requests=[];
     for(let i=-d;i<=d;i++)for(let j=-d;j<=d;j++)requests.push(get(x+i,y+j,abort.signal));
     const rows=(await Promise.all(requests)).flat();
     if(dead||run!==seq||!enabled)return;
     const candidates=rows.map(r=>({r,dist:distance(center.lon,center.lat,r[3][0][0])})).filter(o=>o.dist<radius&&o.r[1]>=3);
     // Prefer towers and nearby structures; cap live geometries for modest GPUs.
     candidates.sort((a,b)=>(a.dist-Math.min(a.r[1],200)/100)-(b.dist-Math.min(b.r[1],200)/100));
     const picked=candidates.slice(0,950);
     const result=styled?buildArchitecturalPrimitives(C,picked):buildFlatPrimitives(C,picked);
     if(dead||run!==seq||!enabled){for(const p of result.primitives)p.destroy();return}
     clearScene();
     primitives=result.primitives.map(p=>viewer.scene.primitives.add(p));
     onStatus(result.parts.toLocaleString('en-US')+(styled?' styled OSM model parts':' simple OSM model parts'));viewer.scene.requestRender();
   }catch(e){if(!dead&&run===seq&&e.name!=='AbortError'){key='';onStatus('OSM model layer unavailable')}}
 }
 return {update,setStyle(show){if(styled===show)return;styled=show;key='';if(enabled&&last)update(last)},setEnabled(show){enabled=show;if(!show){clear();onStatus('OSM models off')}else if(last)update(last)},dispose(){if(dead)return;clear();dead=true;cache.clear()}};
}

function buildFlatPrimitives(C,picked){
 const instances=[];
 for(const {r} of picked){
   const [id,top,base,rings]=r;if(!rings?.[0]||rings[0].length<3||top<=base)continue;
   try{
     const geom=rings.map(ring=>C.Cartesian3.fromDegreesArray(ring.flat()));
     const hierarchy=new C.PolygonHierarchy(geom[0],geom.slice(1).filter(a=>a.length>=3).map(a=>new C.PolygonHierarchy(a)));
     const tone=top>80?'#aeb7bd':top>35?'#c3c0b7':'#d0c8b7';
     const geometry=new C.PolygonGeometry({polygonHierarchy:hierarchy,height:top,extrudedHeight:base,vertexFormat:C.PerInstanceColorAppearance.VERTEX_FORMAT,arcType:C.ArcType.GEODESIC});
     instances.push(new C.GeometryInstance({geometry,id:'osm-model:'+id,attributes:{color:C.ColorGeometryInstanceAttribute.fromColor(C.Color.fromCssColorString(tone))}}));
   }catch(_){}
 }
 const primitives=instances.length?[new C.Primitive({geometryInstances:instances,appearance:new C.PerInstanceColorAppearance({closed:true,translucent:false,flat:false}),asynchronous:true,allowPicking:false,releaseGeometryInstances:true})]:[];
 return {primitives,parts:instances.length};
}
