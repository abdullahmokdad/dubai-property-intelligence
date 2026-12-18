"""Build location crosswalk and offline OSM vector tiles, preserving provenance.
No estimated locations or fuzzy-name-only links. A record without a unique name/spatial match stays unmatched."""
import argparse, collections, gzip, json, math, re, sqlite3, time
from pathlib import Path
import duckdb, numpy as np, shapely, mapbox_vector_tile as mvt
from shapely.geometry import shape, mapping, Point, box, LineString, Polygon
from shapely.ops import polygonize, unary_union
from shapely import STRtree
from app.config import STATIC,WAREHOUSE
EXT=20037508.342789244
def norm(s):
    s=str(s or '').lower().translate(str.maketrans('أإآىةـ','ااايه '))
    return re.sub(r'[^a-z0-9\u0621-\u064a]','',s)
def canonical_name(s):
    # Conservative spelling-only variants: articles, suffix Tower, and Roman unit/tower numerals.
    text=str(s or '').lower()
    if re.search(r'[ء-ي]',text):return norm(text)
    tokens=re.findall(r'[a-z0-9]+',text)
    if tokens and tokens[0]=='the':tokens=tokens[1:]
    if tokens and tokens[-1]=='tower':tokens=tokens[:-1]
    roman={'i':'1','ii':'2','iii':'3','iv':'4','v':'5','vi':'6','vii':'7','viii':'8','ix':'9','x':'10'}
    if len(tokens)>1 and tokens[-1] in roman:tokens[-1]=roman[tokens[-1]]
    value=''.join(tokens)
    return value if len(value)>=5 and any(ch.isalpha() for ch in value) else ''
def load(p):
    with p.open(encoding='utf-8') as f:
        for line in f:yield json.loads(line)
def geom(d):return shape(d['geometry'])
def project(g):
    def f(a):
        out=np.empty_like(a)
        out[:,0]=a[:,0]*EXT/180
        lat=np.clip(a[:,1],-85.05,85.05)*np.pi/180
        out[:,1]=np.log(np.tan(np.pi/4+lat/2))*EXT/np.pi
        return out
    return shapely.transform(g,f)
def bbox_for(z,x,y):
    span=2*EXT/(2**z);left=-EXT+x*span;top=EXT-y*span;return left,top-span,left+span,top
def tile_indices(g,z):
    span=2*EXT/2**z;a,b,c,d=g.bounds
    x0=int((a+EXT)/span);x1=int((c+EXT)/span);y0=int((EXT-d)/span);y1=int((EXT-b)/span)
    return ((x,y) for x in range(x0,x1+1) for y in range(y0,y1+1))
def checks(geom):
    if geom.is_empty:return False
    return geom.geom_type in ('Polygon','MultiPolygon','LineString','MultiLineString','Point','MultiPoint')
def tile_layers(db,kind,levels,features):
    """features: list of (layer, projected geometry, properties). Tile clipping is buffered."""
    for z in levels:
        start=time.time();bins=collections.defaultdict(list)
        for i,(layer,g,props) in enumerate(features):
            if z==10 and layer=='road' and props.get('class') not in ('motorway','trunk','primary','secondary','motorway_link','trunk_link','primary_link'):continue
            if z==11 and layer=='road' and props.get('class') in ('residential','unclassified','living_street'):continue
            if g.is_empty:continue
            for x,y in tile_indices(g,z):bins[x,y].append(i)
        buffer=2*EXT/(2**z)/4096*16
        payload=[]
        for (x,y),indices in bins.items():
            bb=bbox_for(z,x,y);clip=box(*bb).buffer(buffer,join_style=2);layers=collections.defaultdict(list)
            for i in indices:
                layer,g,props=features[i]
                try:
                    if not clip.covers(g):g=g.intersection(clip)
                    if not checks(g):continue
                    if z<=12:g=g.simplify(2*EXT/(2**z)/4096*.6,preserve_topology=True)
                    if not checks(g):continue
                    layers[layer].append({'geometry':g,'properties':props})
                except Exception:continue
            if not layers:continue
            try:
                raw=mvt.encode([{'name':name,'features':fs} for name,fs in layers.items()],default_options={'quantize_bounds':bb,'extents':4096,'check_winding_order':True})
                payload.append((kind,z,x,y,gzip.compress(raw,compresslevel=4)))
            except Exception as e:
                raise RuntimeError(f'encoding failed for {kind}/{z}/{x}/{y}: {e}')
            if len(payload)>=100:
                db.executemany('insert into tiles values(?,?,?,?,?)',payload);db.commit();payload=[]
        if payload:db.executemany('insert into tiles values(?,?,?,?,?)',payload);db.commit()
        print('tiles',kind,z,len(bins),'seconds',round(time.time()-start,1),flush=True)
def match(buildings,points,out,source):
    # Each building geometry is one OSM building outline. Names on OSM nodes are
    # usable only when the actual named node is uniquely contained in a footprint.
    geoms=[geom(b) for b in buildings];tree=STRtree(geoms)
    idx=collections.defaultdict(set);canonical_idx=collections.defaultdict(set);point_idx=collections.defaultdict(set)
    for i,b in enumerate(buildings):
        for n in b.get('names',[]):
            if len(norm(n))>=3:idx[norm(n)].add(i)
            if canonical_name(n):canonical_idx[canonical_name(n)].add(i)
    for p in points:
        point=Point(p['x'],p['y']);hits=tree.query(point,predicate='within')
        if len(hits)==1:
            i=int(hits[0])
            for n in p['names']:
                if len(norm(n))>=3:point_idx[norm(n)].add(i)
    geo=json.loads((STATIC/'dubai_communities.geojson').read_text())
    areas={};alias={'dubaimarina':'marsadubai','palmjumeirah':'nakhlatjumeira','jumeirahvillagecircle':'albarshasouthfourth','jvc':'albarshasouthfourth'}
    for f in geo['features']:
        g=geom(f);pr=f['properties']
        for k in ('shapeName','CNAME_E','CNAME_A'):
            if pr.get(k):areas[norm(pr[k])]=g
    con=duckdb.connect(str(out/'building_links.duckdb'));key_rows=con.execute('select building_key,area,area_ar,building_name,building_name_ar,project,records from building_keys').fetchall()
    accepted=[];statuses=collections.Counter();matched_polys=set();unlinked=[];match_rows=[]
    def unique_group(ids):
        if len(ids)<=1:return ids
        # Do not double-count near-identical way/relation copies of the SAME footprint.
        inds=list(ids);base=max(inds,key=lambda j:geoms[j].area)
        if all(geoms[base].intersection(geoms[j]).area/max(geoms[base].area,geoms[j].area,1e-15)>.85 for j in inds):return {base}
        return ids
    for key,area,area_ar,name,arabic,proj,records in key_rows:
        a=areas.get(norm(area))
        if a is None:a=areas.get(alias.get(norm(area),''))
        if a is None:a=areas.get(norm(area_ar))
        ns={norm(name),norm(arabic)}-{''}
        direct=set.union(set(),*(idx.get(n,set()) for n in ns))
        via=set.union(set(),*(point_idx.get(n,set()) for n in ns))
        # Community boundary is mandatory. Allow a modest boundary tolerance only if
        # direct exact match exists and unique, to reconcile small older boundary differences.
        chosen=None;method='';status='unmatched'
        if a is None:status='community not resolved'
        else:
            d=unique_group({i for i in direct if a.covers(geoms[i].representative_point())})
            p=unique_group({i for i in via if a.covers(geoms[i].representative_point())})
            if len(d)==1:chosen=next(iter(d));method='Exact building name + community'
            elif len(d)==0 and len(p)==1:chosen=next(iter(p));method='Exact named OSM point within footprint + community'
            elif len(d|p)>1:status='ambiguous name in community'
            elif not d and not p:
                # Very small boundary tolerance, disclosed as a separate method.
                near=unique_group({i for i in direct if a.distance(geoms[i].representative_point())<=.0005})
                if len(near)==1:chosen=next(iter(near));method='Exact name + near community boundary (≤55 m)'
                else:
                    cn=canonical_name(name)
                    variants=unique_group({i for i in canonical_idx.get(cn,set()) if a.covers(geoms[i].representative_point())}) if cn else set()
                    # A single distinct OSM outline meeting this controlled lexical rule and in
                    # the named DLD community. No general edit-distance or nearest-building guesses.
                    if len(variants)==1:chosen=next(iter(variants));method='Controlled name variant + community'
                    elif len(variants)>1:status='ambiguous normalized name in community'
                    elif direct or via:status='named candidate outside verified community'
                    else:status='no exact OSM name'
        if chosen is None:
            statuses[status]+=records;unlinked.append((key,status));continue
        b=buildings[chosen];pt=geoms[chosen].representative_point();matched_polys.add(chosen)
        accepted.append((key,b['id'],pt.x,pt.y,method,b['height'],b['height_source'],(' '.join(b['names'])) or name))
        statuses[method]+=records
        match_rows.append({'key':key,'osm_id':b['id'],'name':name,'area':area,'transactions':records,'lon':pt.x,'lat':pt.y,'method':method})
    con.execute('''create or replace table building_matches(building_key BIGINT,osm_id VARCHAR,lon DOUBLE,lat DOUBLE,method VARCHAR,height DOUBLE,height_source VARCHAR,osm_name VARCHAR)''')
    if accepted:con.executemany('insert into building_matches values(?,?,?,?,?,?,?,?)',accepted)
    con.execute('create or replace table building_unmatched(building_key BIGINT,reason VARCHAR)')
    if unlinked:con.executemany('insert into building_unmatched values(?,?)',unlinked)
    con.execute('checkpoint');con.close()
    report={'source':source,'named_transactions':sum(r[-1] for r in key_rows),'named_keys':len(key_rows),'matched_keys':len(accepted),'matched_buildings':len(matched_polys),'matched_transactions':sum(r['transactions'] for r in match_rows),'methods_and_unmatched':dict(statuses),'footprints':len(buildings),'recorded_height':sum(b['height_source']=='OSM recorded height' for b in buildings),'levels_estimate':sum(b['height_source']=='Estimated from OSM levels' for b in buildings),'unknown_height':sum(b['height']==0 for b in buildings),'top_matches':sorted(match_rows,key=lambda r:-r['transactions'])[:20]}
    (out/'building_map_audit.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
    print('match audit',json.dumps({k:v for k,v in report.items() if k!='top_matches'},ensure_ascii=False),flush=True)
    return report
def attach_parts(buildings,parts):
    geoms=[geom(b) for b in buildings];tree=STRtree(geoms);by_id={b['id']:i for i,b in enumerate(buildings)}
    associated=collections.defaultdict(list);features=[]
    for part in parts:
        g=geom(part);parent=None
        if part['id'] in by_id:parent=by_id[part['id']]
        else:
            hits=[]
            for i in tree.query(g):
                i=int(i)
                if g.area>0 and geoms[i].intersection(g).area/g.area>=.9:hits.append(i)
            if len(hits)==1:parent=hits[0]
        if parent is not None:
            b=buildings[parent];associated[parent].append(part);osm_id=b['id'];name=next(iter(b['names']),'')
        else:osm_id=part['id'];name=next(iter(part['names']),'')
        features.append(('building',project(g),{'osm_id':osm_id,'name':name,'height':part['height'],'base':part['base'],'height_source':part['height_source']+' · mapped building part','building':'part'}))
    for i,ps in associated.items():
        b=buildings[i];tallest=max(ps,key=lambda p:p['height'])
        # Rendering the full parent as a tower would hide real mapped parts.
        b['render_height']=0 if b['height']>=.7*tallest['height'] and b['height']>30 else b['height']
        if tallest['height']>b['height']:
            b['height']=tallest['height'];b['height_source']='Maximum mapped building-part height ('+tallest['height_source']+')'
    return features,len(associated)
def land_from_coast(coasts,bbox):
    boundary=box(*bbox);lines=[]
    for d in coasts:
        g=geom(d).intersection(boundary)
        if g.geom_type=='LineString':lines.append(g)
        elif g.geom_type=='MultiLineString':lines.extend(g.geoms)
    if not lines:return []
    polys=list(polygonize(unary_union(lines+[boundary.boundary])))
    if not polys:return []
    tree=STRtree(polys);votes=collections.Counter();water_votes=collections.Counter()
    for line in lines:
        cs=list(line.coords)
        for a,b in zip(cs,cs[1:]):
            dx=b[0]-a[0];dy=b[1]-a[1];ll=math.hypot(dx,dy)
            if ll<1e-7:continue
            for sign,side in [(1,votes),(-1,water_votes)]:
                mid=Point((a[0]+b[0])/2-sign*dy/ll*.00001,(a[1]+b[1])/2+sign*dx/ll*.00001)
                for i in tree.query(mid,predicate='within'):side[int(i)]+=ll
    return [polys[i] for i,v in votes.items() if v>water_votes[i]]
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('extract');a=p.parse_args();extr=Path(a.extract);out=WAREHOUSE
    source=json.loads((extr/'extract.json').read_text())
    buildings=list(load(extr/'building.jsonl'));points=list(load(extr/'point.jsonl'))
    parts=list(load(extr/'parts.jsonl')) if (extr/'parts.jsonl').exists() else []
    part_features,parents=attach_parts(buildings,parts) if parts else ([],0)
    source['counts']['building_parts']=len(parts)
    report=match(buildings,points,out,source);del points
    report['mapped_3d_parts']=len(parts);report['parent_buildings_with_parts']=parents
    (out/'building_map_audit.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
    target=out/'city_tiles.sqlite';db=sqlite3.connect(target)
    db.execute('create table if not exists tiles(kind TEXT,z INT,x INT,y INT,data BLOB,PRIMARY KEY(kind,z,x,y)) WITHOUT ROWID')
    db.execute('create table if not exists metadata(name text primary key,value text)')
    db.execute("delete from tiles where kind='buildings'");db.commit()
    features=[]
    for building in buildings:
        b=building;g=geom(b)
        props={'osm_id':b['id'],'name':next(iter(b['names']),''),'height':b.get('render_height',b['height']),'base':0,'height_source':b['height_source'],'building':b['building']}
        features.append(('building',project(g),props))
    features.extend(part_features);print('building features incl parts',len(features),flush=True)
    tile_layers(db,'buildings',[13,14],features);del features,buildings
    if db.execute("select count(*) from tiles where kind='context'").fetchone()[0]:
        db.execute('insert or replace into metadata values(?,?)',('source',json.dumps(source)));db.commit();db.close();print('Tile DB size',target.stat().st_size,flush=True);raise SystemExit(0)
    coasts=list(load(extr/'coast.jsonl'))
    context=[]
    land=land_from_coast(coasts,source['bbox'])
    for g in land:context.append(('land',project(g),{}))
    print('coast land',len(land), 'area',sum(g.area for g in land),flush=True)
    for kind in ['road','water','green','coast']:
        for r in load(extr/(kind+'.jsonl')):
            g=geom(r)
            if g.is_empty:continue
            context.append((kind,project(g),{'class':r.get('class',''),'name':r.get('name','')}))
    tile_layers(db,'context',[10,11,12],context);db.execute('insert into metadata values(?,?)',('source',json.dumps(source)));db.commit();db.close()
    print('Tile DB size',target.stat().st_size,flush=True)
