// Copy official package assets into the local static directory; no runtime CDN.
import {mkdirSync,copyFileSync,cpSync,existsSync} from 'node:fs';
import {join} from 'node:path';
const target='static/vendor';
mkdirSync(target,{recursive:true});
const ml='node_modules/maplibre-gl';
for(const name of ['maplibre-gl.mjs','maplibre-gl-worker.mjs','maplibre-gl.css']){
  copyFileSync(join(ml,'dist',name),join(target,name));
}
const shared=join(ml,'dist','maplibre-gl-shared.mjs');
if(existsSync(shared))copyFileSync(shared,join(target,'maplibre-gl-shared.mjs'));
if(existsSync(join(ml,'LICENSE.txt')))copyFileSync(join(ml,'LICENSE.txt'),join(target,'MAPLIBRE-LICENSE.txt'));
cpSync('node_modules/cesium/Build/Cesium',join(target,'cesium'),{recursive:true});
for(const file of ['LICENSE.md','ThirdParty.json']){
  if(existsSync(join('node_modules/cesium',file)))copyFileSync(join('node_modules/cesium',file),join(target,'cesium',file));
}
console.log('Local mapping assets installed.');
