import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const html=fs.readFileSync(new URL('./index.html',import.meta.url),'utf8');
const script=html.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
assert.ok(!html.includes('<header>'));
assert.ok(!html.includes('eyebrow'));
assert.ok(html.indexOf('class="brand"')>html.indexOf('class="workspace"'));
assert.ok(html.indexOf('class="connection"')<html.indexOf('id="scene"'));
for(const [query,model] of [['?printer=L','L'],['?printer=XL','XL'],['','XL']]) {
 const image={},loading={},brand={setAttribute(k,v){this[k]=v;},querySelector(){return image;}};
 const document={body:{dataset:{}},title:'',querySelector(selector){return selector==='.brand'?brand:loading;}};
 vm.runInNewContext(script,{document,location:{search:query},URLSearchParams});
 assert.equal(document.body.dataset.printer,model);
 assert.equal(loading.textContent,'Cargando VERTEX '+model);
 assert.equal(image.alt,'VERTEX '+model);
 assert.equal(brand.href,'/?printer='+model);
 if(model==='L')assert.equal(image.src,'/assets/vertex-l-logo.svg');
}
console.log('Viewer identity and loading text selected before loading Three.js; logo/status inside the viewport.');
