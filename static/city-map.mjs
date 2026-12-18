/* Dual-mode city atlas: photorealistic imagery and offline OSM analytics share
   the same filtered DLD crosswalk, selection panel, and transaction history. */
import {createOfflineMap} from './offline-map.mjs';

export function renderCity({data,audit,photoConfig,set,panel,kpi,table,note,api,params,esc,num,compact,aed,pct}){
 const $=s=>document.querySelector(s), views={
  marina:{center:[55.1427,25.0816],zoom:15.1,pitch:60,bearing:-38,photoRange:1800},
  downtown:{center:[55.2748,25.1972],zoom:15,pitch:59,bearing:-30,photoRange:2100,photoHeight:560},
  business:{center:[55.2664,25.1831],zoom:14.8,pitch:58,bearing:-30,photoRange:2800},
  palm:{center:[55.1356,25.1083],zoom:14.0,pitch:51,bearing:-30,photoRange:6500},
  overview:{center:[55.235,25.140],zoom:11.8,pitch:15,bearing:0,photoRange:19000}
 };
 let mapStatus='Initializing atlas…';
 let all=data.buildings||[],byId=new Map(all.map(b=>[b.osm_id,b])),selected=null,selectedProps={},metric='transactions',mode='offline',engine=null,pendingDispose=null,gen=0,dead=false,overlay=true,models=true,styled=true,quality='balanced',isTop=false,detailSeq=0,selectedArea=$('#area')?.value||'',lastView=views.marina,photoReady=false,loadingMode=false;
 const configured=Boolean(photoConfig?.configured);
 function scopeView(){return selectedArea&&all.length?{center:[all[0].lon,all[0].lat],zoom:15,pitch:56,bearing:-30,photoRange:2300}:views.marina}
 lastView=scopeView();
 const summary=()=>'<div class="cards city-kpis">'+kpi('◈','Matched buildings',num(all.length),'Distinct linked OSM footprints')+kpi('⇄','Matched transactions',num(data.matched_transactions),'Current filter selection')+kpi('⌖','Mapping coverage',pct(data.coverage),'Of all selected records')+kpi('✓','Named record coverage',pct(data.named_coverage),'Of records with a building name')+'</div>';
 const quick='<div class="city-quick"><button data-fly="marina" class="active">Dubai Marina</button><button data-fly="downtown">Downtown</button><button data-fly="business">Business Bay</button><button data-fly="palm">Palm Jumeirah</button><button data-fly="overview">City overview</button></div>';
 const controls='<div class="city-toolbar"><div class="city-search"><input id="citysearch" placeholder="Search matched DLD buildings…" autocomplete="off" aria-label="Search matched buildings"><div id="citysuggest" class="city-suggestions" hidden></div></div><select id="citymetric" aria-label="Color data by"><option value="transactions">Transaction count</option><option value="value_aed">Total recorded value</option><option value="median_sqm">Median AED/m²</option><option value="median_price">Median transaction value</option></select><button class="button secondary" id="cityoverlay" aria-pressed="true">Data overlay: On</button><button class="button secondary" id="citymodels" aria-pressed="true">OSM models: On</button><button class="button secondary" id="cityfacades" aria-pressed="true" title="Simulated materials and facade details">Facades: Styled</button><button class="button secondary" id="citypitch">Top-down view</button><button class="button secondary" id="cityreset">Reset</button><button class="button secondary" id="cityexpand" title="Expand map">⛶ Expand</button></div>';
 const modeControls='<div class="city-modebar"><div class="city-mode-tabs" role="group" aria-label="Map view"><button id="photo-mode" class="city-mode" type="button"><span class="mode-icon">◉</span><span><strong>Live city imagery</strong><small>Google imagery + optional OSM 3D</small></span></button><button id="offline-mode" class="city-mode" type="button"><span class="mode-icon">◈</span><span><strong>Analytical 3D</strong><small>OSM geometry · offline</small></span></button></div><div class="city-mode-extra"><span id="photo-marker-count"></span><span id="photo-model-count"></span><label id="city-quality-label" hidden>Detail <select id="cityquality" aria-label="Photorealistic detail"><option value="balanced">Balanced</option><option value="high">High</option></select></label></div></div>';
 const legend='<div class="city-legend"><b id="citylegendtitle">Transaction count · log scale</b><div class="city-gradient"></div><div class="city-range"><span>Low</span><span id="citymax">High</span></div><div class="city-swatch" id="citylegendmeaning"><i></i> Unmatched OSM footprint</div></div>';
 const ranking=()=>all.length?all.slice(0,12).map(b=>'<button data-building="'+esc(b.osm_id)+'" class="city-rank"><span><b>'+esc(b.name)+'</b><small>'+esc(b.area)+'</small></span><span>'+num(b.transactions)+'<small>'+aed(b.value_aed)+'</small></span><span>↗</span></button>').join(''):'<p class="sub">No geographic matches under these filters. The other BI pages retain all transactions.</p>';
 const initialDetail=()=>'<div class="city-selection-label">BUILDING INTELLIGENCE</div><h3>Select a linked building</h3><p>'+(mode==='photo'?'Click a colored DLD marker or search a building. Toggle OSM models to compare reconstructed buildings with the live imagery.':'Teal and gold buildings have matched DLD records. Gray footprints are mapped structures without a selected matched record.')+'</p>';
 set(panel('Dubai building atlas','Real Dubai imagery with reconstructed building geometry and simulated façades. Switch styling or explore the independent analytical view.',modeControls+'<div id="citynotice" class="city-notice" hidden></div>'+quick+controls+'<div class="city-frame" id="cityframe"><div id="map" role="region" aria-label="Interactive 3D Dubai building map"></div>'+legend+'<div class="city-map-status" id="citystatus">Initializing atlas…</div><a id="photo-osm-credit" class="photo-osm-credit" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener" hidden>3D geometry © OpenStreetMap contributors · Simulated façades</a><div id="cityselected" class="city-selection">'+initialDetail()+'</div></div><p class="sub city-attribution" id="cityattribution"></p>')+'<div id="citysummary">'+summary()+'</div>'+
 '<div class="layout half city-list-row">'+panel('Leading matched buildings','Sorted by transaction count','<div id="cityranking">'+ranking()+'</div>')+panel('Map coverage and methodology','Only verified crosswalk matches are linked','<div class="detail-grid">'+[['OSM buildings in extracted urban region',audit.footprints],['Mapped building parts',audit.mapped_3d_parts],['OSM recorded heights',audit.recorded_height],['Floor-derived heights',audit.levels_estimate],['Height unavailable; displayed flat offline',audit.unknown_height],['Matched DLD building keys, all dates',audit.matched_keys],['Distinct DLD name/area keys',audit.named_keys]].map(([name,v])=>'<div class="detail">'+esc(name)+'<b>'+num(v)+'</b></div>').join('')+'</div>'+note('The geographic crosswalk uses building names and community boundaries. Ambiguous and unmatched records remain unlinked. Photorealistic imagery is not used to infer new property matches.'))+'</div><div id="citytransactions"></div>');
 function status(s){mapStatus=s;if(!dead&&$('#citystatus'))$('#citystatus').textContent=s}
 function warning(msg){const el=$('#citynotice');if(!el||dead)return;el.hidden=!msg;el.textContent=msg||''}
 function updateLegend(){
   const mx=Math.max(1,...all.map(b=>Math.max(0,Number(b[metric])||0)));
   $('#citylegendtitle').textContent=$('#citymetric').selectedOptions[0].textContent+' · log scale';
   $('#citymax').textContent=metric==='transactions'?compact(mx):metric==='median_sqm'?num(mx)+' AED/m²':aed(mx);
   $('#citylegendmeaning').innerHTML=mode==='photo'?'<i class="marker-dot"></i> DLD location marker':'<i></i> Unmatched OSM footprint';
   $('.city-legend').hidden=!overlay;
 }
 function updateUI(){
   $('#photo-mode').classList.toggle('active',mode==='photo');
   $('#offline-mode').classList.toggle('active',mode==='offline');
   $('#photo-mode').setAttribute('aria-pressed',String(mode==='photo'));$('#offline-mode').setAttribute('aria-pressed',String(mode==='offline'));
   $('#cityframe').classList.toggle('photo-frame',mode==='photo');
   $('#city-quality-label').hidden=mode!=='photo';$('#photo-marker-count').hidden=mode!=='photo';$('#photo-model-count').hidden=mode!=='photo';$('#citymodels').hidden=mode!=='photo';$('#cityfacades').hidden=mode!=='photo'||!models;$('#cityfacades').textContent='Facades: '+(styled?'Styled':'Simple');$('#cityfacades').setAttribute('aria-pressed',String(styled));$('#photo-osm-credit').hidden=mode!=='photo'||!models;$('#citymodels').textContent='OSM models: '+(models?'On':'Off');$('#citymodels').setAttribute('aria-pressed',String(models));
   $('#citypitch').textContent=isTop?(mode==='photo'?'Tilted view':'3D view'):(mode==='photo'?'Top-down view':'2D view');
   $('#cityoverlay').textContent='Data overlay: '+(overlay?'On':'Off');$('#cityoverlay').setAttribute('aria-pressed',String(overlay));
   $('#cityattribution').innerHTML=mode==='photo'?'Live imagery: Google Maps Platform via Cesium ion (internet required). Dubai imagery tested lacks detailed 3D buildings. Optional reconstructed models: <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap contributors (ODbL)</a> · Geofabrik. Models use known/floor-derived heights, approximate base elevation, simulated architectural materials, windows and facade patterns (not observed building detail); only nearby structures with heights are shown, and they may overlap existing Google 3D. DLD markers are independent linked locations.':'Offline geometry: <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap contributors (ODbL)</a> · Geofabrik · DLD. Heights are recorded or estimated from floor count; unknown height is flat. Links are not cadastral verification.';
   if(!selected)$('#cityselected').innerHTML=initialDetail();updateLegend();
 }
 function disposeEngine(){let p=pendingDispose;pendingDispose=null;if(engine){engine.dispose();engine=null}if(p)p();$('#map')?.replaceChildren()}
 async function activate(next,{user=false,reason=''}={}){
    if(dead)return;if(next==='photo'&&!configured){warning('Photorealistic token is not configured. The offline map is available.');return}
    if(next===mode&&(engine||loadingMode)){if(reason)warning(reason);return}
    const thisGen=++gen;disposeEngine();mode=next;loadingMode=true;photoReady=false;isTop=false;
    if(user){try{sessionStorage.setItem('dpi-city-preferred',next)}catch(_){}}
    warning(reason);updateUI();status(next==='photo'?'Loading photorealistic viewer…':'Loading offline city geometry…');
    const common={initial:lastView,views,data,metric,selected,overlay,models,styled,quality,esc,num,aed,onPick:(b,p)=>show(b,p,false),onStatus:s=>{if(!dead&&gen===thisGen)status(s)}};
    try{
      if(next==='photo'){
        const {createPhotoMap}=await import('./photo-map.mjs');if(dead||gen!==thisGen)return;
        const result=await createPhotoMap($('#map'),{...common,isCurrent:()=>!dead&&gen===thisGen,registerCleanup:f=>{if(gen===thisGen)pendingDispose=f;else f()},onFail:s=>{if(!dead&&gen===thisGen){loadingMode=false;activate('offline',{reason:s+' Switched to analytical 3D; no records were lost.'})}},onModels:s=>{if(!dead&&gen===thisGen)$('#photo-model-count').textContent=s},onMarkerCount:(n,total,show)=>{if(!dead&&gen===thisGen)$('#photo-marker-count').textContent=show?num(n)+' local markers · '+num(total)+' linked buildings':'Data markers hidden'}});
        if(dead||gen!==thisGen){result?.dispose();return}if(!result){loadingMode=false;activate('offline',{reason:'Photorealistic imagery not available. Switched to offline 3D.'});return}engine=result;pendingDispose=null;
      }else engine=createOfflineMap($('#map'),common);
      loadingMode=false;engine.setData(data);engine.setMetric(metric);engine.setOverlay(overlay);engine.setFacade?.(styled);if(selected){const b=byId.get(selected);engine.select(b,selectedProps,false)}
    }catch(e){if(dead||gen!==thisGen)return;loadingMode=false;if(next==='photo')activate('offline',{reason:'Photorealistic viewer could not start. Switched to offline 3D.'});else status('Offline map requires WebGL. Other analytical panels remain usable.')}
 }
 function clearSelection(){selected=null;selectedProps={};detailSeq++;engine?.select(null,{},false);$('#cityselected').innerHTML=initialDetail();$('#citytransactions').innerHTML=''}
 async function show(b,props={},fly=false){
    if(dead)return;const id=b?.osm_id||props.osm_id;if(!id)return;
    selected=id;selectedProps=props;const thisDetail=++detailSeq,name=b?.name||props.name||'Unnamed building',h=b?.height??props.height,hSource=b?.height_source||props.height_source||'Unknown';
    if(b&&fly){lastView={center:[b.lon,b.lat],zoom:16.1,pitch:62,bearing:lastView.bearing,photoRange:Math.max(650,(b.height||0)*2.2),photoHeight:b.height||0};isTop=false;$('.city-mode-extra')&&updateUI()}
    engine?.select(b,props,fly);
    $('#cityselected').innerHTML='<div class="city-selection-label">'+(b?'MATCHED DLD BUILDING':'OPENSTREETMAP BUILDING')+'</div><h3>'+esc(name)+'</h3><p>'+esc(b?.area||'No selected matched record')+'</p>'+(b?'<div class="city-detail-grid"><div><small>Transactions</small><strong>'+num(b.transactions)+'</strong></div><div><small>Recorded value</small><strong>'+aed(b.value_aed)+'</strong></div><div><small>Median AED/m²</small><strong>'+num(b.median_sqm)+'</strong></div><div><small>Median transaction</small><strong>'+aed(b.median_price)+'</strong></div></div><p class="city-method">'+esc(b.method)+'</p>':'<p>Physical outline only. No DLD transaction has been linked under the active filters.</p>')+'<p class="city-height">'+(h>0?num(h)+' m · '+esc(hSource):'OSM height not supplied')+'</p><a class="city-osm" href="https://www.openstreetmap.org/'+(id.startsWith('r')?'relation':'way')+'/'+esc(id.slice(1))+'" target="_blank" rel="noopener">View source geometry ↗</a>';
    if(!b){$('#citytransactions').innerHTML='';return}
    $('#citytransactions').innerHTML=panel('Registered transactions · '+b.name,'Latest 30 matching DLD records','<div class="loading">Loading…</div>');
    try{const d=await api('/api/city/building/'+encodeURIComponent(b.osm_id)+'?'+params());if(dead||detailSeq!==thisDetail||selected!==id)return;$('#citytransactions').innerHTML=panel('Registered transactions · '+b.name,'Latest '+d.transactions.length+' matching DLD records',table(['Date','Property type','Rooms','Registration','Amount (AED)','Area (m²)','AED/m²','Project'],d.transactions.map(r=>[r.transaction_date,r.property_type,r.rooms,r.registration,num(r.amount_aed),r.size_sqm==null?'—':Number(r.size_sqm).toFixed(1),num(r.price_sqm),r.project||'—'])))}
    catch(e){if(!dead&&detailSeq===thisDetail)$('#citytransactions').innerHTML=note(e.message)}
 }
 $('#photo-mode').onclick=()=>activate('photo',{user:true});$('#offline-mode').onclick=()=>activate('offline',{user:true});
 if(!configured){$('#photo-mode').disabled=true;$('#photo-mode').title='Local Cesium token is not configured'}
 $('#citymetric').onchange=e=>{metric=e.target.value;engine?.setMetric(metric);updateLegend()};
 $('#cityquality').onchange=e=>{quality=e.target.value;engine?.setQuality?.(quality)};
 $('#citymodels').onclick=()=>{models=!models;engine?.setModels?.(models);updateUI()};
 $('#cityfacades').onclick=()=>{styled=!styled;engine?.setFacade?.(styled);updateUI()};
 $('#cityexpand').onclick=async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await $('#cityframe').requestFullscreen()}catch(_){$('#cityframe').scrollIntoView({behavior:'smooth'})}};const resize=()=>engine?.resize();document.addEventListener('fullscreenchange',resize);
 $('#cityoverlay').onclick=()=>{overlay=!overlay;engine?.setOverlay(overlay);updateUI()};
 $('#citypitch').onclick=()=>{isTop=!isTop;engine?.topDown(isTop);updateUI()};
 $('#cityreset').onclick=()=>{clearSelection();lastView=scopeView();isTop=false;engine?.flyView(lastView);updateUI()};
 document.querySelectorAll('[data-fly]').forEach(btn=>btn.onclick=()=>{document.querySelectorAll('[data-fly]').forEach(b=>b.classList.toggle('active',b===btn));lastView=views[btn.dataset.fly];isTop=lastView.pitch<5;engine?.flyView(lastView);updateUI()});
 function bindRanking(){document.querySelectorAll('[data-building]').forEach(btn=>btn.onclick=()=>show(byId.get(btn.dataset.building),{},true))}bindRanking();
 const sug=$('#citysuggest'),search=$('#citysearch');
 function suggestions(){const q=search.value.trim().toLowerCase();const score=b=>{const n=b.name.toLowerCase();return n===q?0:n.startsWith(q)?1:n.includes(q)?2:b.area.toLowerCase().includes(q)?3:4};let rows=q?all.filter(b=>score(b)<4).sort((a,b)=>score(a)-score(b)||b.transactions-a.transactions).slice(0,9):all.slice(0,6);sug.hidden=false;sug.innerHTML=rows.length?rows.map(b=>'<button type="button" data-result="'+esc(b.osm_id)+'"><b>'+esc(b.name)+'</b><small>'+esc(b.area)+' · '+num(b.transactions)+' records</small></button>').join(''):'<span>No matching DLD building in the selected filters</span>';sug.querySelectorAll('[data-result]').forEach(btn=>btn.onclick=()=>{let b=byId.get(btn.dataset.result);search.value=b.name;sug.hidden=true;show(b,{},true)})}
 search.oninput=suggestions;search.onfocus=suggestions;search.onkeydown=e=>{if(e.key==='Escape')sug.hidden=true;if(e.key==='Enter'){e.preventDefault();sug.querySelector('button')?.click()}};const close=e=>{if(!e.target.closest('.city-search'))sug.hidden=true};document.addEventListener('click',close);
 let preferred='photo';try{preferred=sessionStorage.getItem('dpi-city-preferred')||'photo'}catch(_){}
 activate(configured&&preferred!=='offline'?'photo':'offline',{reason:configured?'':'Photorealistic access is not configured. Using the independent offline atlas.'});
 const cleanup=()=>{dead=true;gen++;detailSeq++;document.removeEventListener('click',close);document.removeEventListener('fullscreenchange',resize);if(document.fullscreenElement===$('#cityframe'))document.exitFullscreen().catch(()=>{});disposeEngine()};
 cleanup.update=d=>{
    if(dead)return;data=d;all=d.buildings||[];byId=new Map(all.map(b=>[b.osm_id,b]));$('#citysummary').innerHTML=summary();$('#cityranking').innerHTML=ranking();bindRanking();engine?.setData(d);status(mapStatus);updateLegend();if(!sug.hidden)suggestions();
    if(selected&&byId.has(selected))show(byId.get(selected),{},false);else if(selected)clearSelection();else $('#cityselected').innerHTML=initialDetail();
    let area=$('#area')?.value||'';if(area!==selectedArea){selectedArea=area;if(all.length){lastView=scopeView();engine?.flyView(lastView)}}
 };
 cleanup.failRefresh=()=>{if(!dead){clearSelection();warning('Failed to refresh the selected filters. Retry or reset the filters; the map data is unchanged.')}};
 cleanup.loading=()=>{if(!dead&&$('#citystatus'))$('#citystatus').textContent='Refreshing DLD data · imagery session preserved…'};
 return cleanup;
}
