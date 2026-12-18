// Procedural architectural materials. This module does NOT read or infer photographic
// facade texture, real window count, actual construction material, or DLD attributes.
// Wall UVs are generated in local floor/bay units on each OSM footprint boundary.
const STYLES = [
  {name:'Blue curtain wall',solid:'#71838d',glass:'#254963',trim:'#bec7ca',margin:.055,sill:.12,band:.035,spacing:2.35,floor:3.7,roof:'#9ba5a7',shine:.55},
  {name:'Silver curtain wall',solid:'#8c979c',glass:'#436275',trim:'#c9d0d2',margin:.05,sill:.10,band:.04,spacing:2.05,floor:3.55,roof:'#919b9f',shine:.52},
  {name:'Warm modern concrete',solid:'#b3a791',glass:'#325060',trim:'#d4c7ad',margin:.13,sill:.20,band:.08,spacing:2.7,floor:3.35,roof:'#b0a797',shine:.27},
  {name:'Residential plaster',solid:'#bdb8aa',glass:'#406477',trim:'#d7d1bc',margin:.22,sill:.22,band:.035,spacing:3.0,floor:3.15,roof:'#b7ae9b',shine:.19},
  {name:'Sandstone / low rise',solid:'#bfae91',glass:'#395665',trim:'#d6c8aa',margin:.27,sill:.24,band:.05,spacing:3.3,floor:3.25,roof:'#b4a791',shine:.16},
];

function hashId(id) {
  // Repeatable palette selection, independent of financial data.
  let h=2166136261;
  for(let i=0;i<id.length;i++){h^=id.charCodeAt(i);h=Math.imul(h,16777619)}
  return h>>>0;
}
export function styleFor(id,height){
  const q=hashId(id.split(':')[0])%100;
  // Consistent palette for building parts sharing an OSM identifier.
  if(height>75) return q<56?0:q<84?1:2;
  if(height>25) return q<20?0:q<42?1:q<74?2:3;
  return q<35?3:4;
}

// Opaque shader: simulated glazing rather than transparent buildings. Anti-alias
// thin mullions analytically with screen-space derivatives (no texture downloads).
const FACADE_SHADER = `
float facadeHash(vec2 p) {
  return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);
}
czm_material czm_getMaterial(czm_materialInput materialInput) {
  czm_material m=czm_getDefaultMaterial(materialInput);
  vec2 uv=materialInput.st;
  vec2 f=fract(uv);
  vec2 d=min(f,1.0-f);
  vec2 footprint=max(fwidth(uv),vec2(0.0001));
  vec2 aa=min(0.4*footprint,vec2(0.25));
  float win=smoothstep(margin-aa.x,margin+aa.x,d.x)*
            smoothstep(sill-aa.y,sill+aa.y,d.y);
  float attenuation=1.0-smoothstep(0.32,1.2,max(footprint.x,footprint.y));
  float coverage=(1.0-2.0*margin)*(1.0-2.0*sill);
  win=mix(coverage,win,attenuation);
  float floorLine=1.0-smoothstep(band-aa.y,band+aa.y,d.y);
  float mullion=1.0-smoothstep(0.018-aa.x,0.018+aa.x,d.x);
  float trim=mix(0.0,max(floorLine*0.7,mullion*0.75),attenuation);
  vec3 n=normalize(materialInput.normalEC);
  vec3 eye=normalize(materialInput.positionToEyeEC);
  float fresnel=pow(clamp(1.0-abs(dot(n,eye)),0.0,1.0),2.5);
  float variation=(facadeHash(floor(uv))-0.5)*attenuation;
  float stripe=(0.5-fract(uv.y))*attenuation;
  vec3 glazing=mix(glassColor.rgb,vec3(0.56,0.69,0.74),0.18+0.38*fresnel);
  glazing*=1.0+0.11*variation+0.12*stripe;
  vec3 structure=mix(solidColor.rgb,trimColor.rgb,trim);
  m.diffuse=mix(structure,glazing,win);
  m.specular=mix(0.08,shine,win);
  m.shininess=mix(9.0,45.0,win);
  // Very subtle cool sky reflection; not an image of the surrounding buildings.
  m.emission=glazing*(0.075*win+0.035*fresnel);
  m.alpha=1.0;
  return m;
}`;

function appearance(C, style) {
  const color=x=>C.Color.fromCssColorString(x);
  return new C.MaterialAppearance({
    materialSupport:C.MaterialAppearance.MaterialSupport.TEXTURED,
    material:new C.Material({
      fabric:{
        type:'DPIArchitecturalFacade'+STYLES.indexOf(style),
        uniforms:{solidColor:color(style.solid),glassColor:color(style.glass),trimColor:color(style.trim),
                  margin:style.margin,sill:style.sill,band:style.band,shine:style.shine},
        source:FACADE_SHADER
      },translucent:false
    }),
    translucent:false,closed:false,faceForward:true,flat:false
  });
}

function area(ring) {
  let s=0;
  const x=ring[0][0],y=ring[0][1];
  for(let i=0;i<ring.length;i++){
    const a=ring[i],b=ring[(i+1)%ring.length];
    s+=(a[0]-x)*(b[1]-y)-(b[0]-x)*(a[1]-y);
  }
  return s;
}
function dropClosing(ring){
  if(ring.length>3&&ring[0][0]===ring.at(-1)[0]&&ring[0][1]===ring.at(-1)[1]) return ring.slice(0,-1);
  return ring;
}

function addWalls(C,batch,ring,base,top,style,id,interior) {
  let coords=dropClosing(ring);
  if(coords.length<3)return;
  // Exterior is CCW and holes are CW, so normal points away from solid.
  if((area(coords)>0)===interior)coords=coords.slice().reverse();
  const seed=(hashId(id)%233)*3;
  const levels0=base/style.floor,levels1=top/style.floor;
  for(let i=0;i<coords.length;i++) {
    const a=coords[i],b=coords[(i+1)%coords.length];
    const ll=C.Cartesian3.fromDegrees(a[0],a[1],base);
    const lr=C.Cartesian3.fromDegrees(b[0],b[1],base);
    const edge=C.Cartesian3.subtract(lr,ll,new C.Cartesian3());
    const width=C.Cartesian3.magnitude(edge);
    if(width<0.25||!Number.isFinite(width))continue;
    const ul=C.Cartesian3.fromDegrees(a[0],a[1],top);
    const ur=C.Cartesian3.fromDegrees(b[0],b[1],top);
    const vertical=C.Cartesian3.subtract(ul,ll,new C.Cartesian3());
    if(C.Cartesian3.magnitude(vertical)<0.05)continue;
    const normal=C.Cartesian3.normalize(C.Cartesian3.cross(edge,vertical,new C.Cartesian3()),new C.Cartesian3());
    const start=batch.position.length/3;
    const bays=Math.max(0.3,Math.round(width/style.spacing));
    const offset=seed+i*17;
    for(const p of [ll,lr,ur,ul]){
      batch.position.push(p.x,p.y,p.z);
      batch.normal.push(normal.x,normal.y,normal.z);
    }
    batch.st.push(offset,levels0,offset+bays,levels0,offset+bays,levels1,offset,levels1);
    batch.indices.push(start,start+1,start+2,start,start+2,start+3);
  }
}
function geometryFromBatch(C,batch) {
  const position=new Float64Array(batch.position);
  const n=position.length/3;
  return new C.Geometry({
    attributes:new C.GeometryAttributes({
      position:new C.GeometryAttribute({componentDatatype:C.ComponentDatatype.DOUBLE,componentsPerAttribute:3,values:position}),
      normal:new C.GeometryAttribute({componentDatatype:C.ComponentDatatype.FLOAT,componentsPerAttribute:3,values:new Float32Array(batch.normal)}),
      st:new C.GeometryAttribute({componentDatatype:C.ComponentDatatype.FLOAT,componentsPerAttribute:2,values:new Float32Array(batch.st)})
    }),
    indices:C.IndexDatatype.createTypedArray(n,batch.indices),
    primitiveType:C.PrimitiveType.TRIANGLES,
    boundingSphere:C.BoundingSphere.fromVertices(position)
  });
}

/** Build batched facades and flat roofs from existing footprint geometry.
 * Models remain true OSM footprints/heights; visual material/detail is illustrative.
 */
export function buildArchitecturalPrimitives(C,picked) {
  const batches=STYLES.map(()=>({position:[],normal:[],st:[],indices:[]}));
  const roofs=[];
  let parts=0;
  for(const {r} of picked){
    const [id,top,base,rings]=r;
    if(!rings?.[0]||rings[0].length<3||top<=base)continue;
    try{
      // Use total height, not relative component height, for style selection.
      const index=styleFor(String(id),top),style=STYLES[index];
      const geom=rings.map(ring=>C.Cartesian3.fromDegreesArray(dropClosing(ring).flat()));
      const hierarchy=new C.PolygonHierarchy(geom[0],geom.slice(1).filter(a=>a.length>=3).map(a=>new C.PolygonHierarchy(a)));
      const roof=new C.PolygonGeometry({polygonHierarchy:hierarchy,height:top,
        vertexFormat:C.PerInstanceColorAppearance.VERTEX_FORMAT,arcType:C.ArcType.GEODESIC});
      roofs.push(new C.GeometryInstance({geometry:roof,id:'osm-roof:'+id,
        attributes:{color:C.ColorGeometryInstanceAttribute.fromColor(C.Color.fromCssColorString(style.roof))}}));
      rings.forEach((ring,j)=>{if(ring.length>=3)addWalls(C,batches[index],ring,base,top,style,String(id),j>0)});
      parts++;
    }catch(_){/* Invalid geometry excluded, just as in the source layer. */}
  }
  const primitives=[];
  for(let i=0;i<batches.length;i++){
    const batch=batches[i];if(!batch.indices.length)continue;
    primitives.push(new C.Primitive({
      geometryInstances:new C.GeometryInstance({geometry:geometryFromBatch(C,batch),id:'facade:'+i}),
      appearance:appearance(C,STYLES[i]),asynchronous:false,allowPicking:false,
      releaseGeometryInstances:true,compressVertices:false
    }));
  }
  if(roofs.length)primitives.push(new C.Primitive({
    geometryInstances:roofs,appearance:new C.PerInstanceColorAppearance({closed:false,translucent:false,flat:false}),
    asynchronous:true,allowPicking:false,releaseGeometryInstances:true
  }));
  return {primitives,parts,facadeBatches:primitives.length-(roofs.length?1:0)};
}
