/* Bounded subtitle profile contract; synthetic packs only. */
'use strict';
const assert = require('node:assert/strict');
const E = require('../tools/editor/pack.js');
const enc = new TextEncoder();

const profile = {version:1, layout:'roo-subtitles-v1', pointer_offset:4,
  table_length_offset:8, blob_size_offset:12, clock_hz:60, cue_ids:[1]};
function packFor(layout = 'roo-subtitles-v1') {
  const tableLength = layout === 'roo-subtitles-v2' ? 104 : 80, runtimeLength = 32 + tableLength;
  const blob = new Uint8Array(8 + runtimeLength), v = new DataView(blob.buffer);
  v.setUint32(0,0x02800000,true); v.setUint32(4,runtimeLength,true);
  v.setUint32(12,0x02800020); v.setUint32(16,tableLength); v.setUint32(20,runtimeLength);
  const t=40; v.setUint32(t,1); v.setUint32(t+4,1); v.setUint32(t+8,0); v.setUint32(t+12,10); blob.set(enc.encode('Original'),t+16);
  if(layout==='roo-subtitles-v2') { v.setUint32(t+80,1); v.setUint32(t+84,1); blob.set(enc.encode('GAME_00.CPK'),t+88); }
  const parts=[{tag:'MTCH',data:new Uint8Array(32)},{tag:'ENTR',data:new Uint8Array(24)},
    {tag:'BLOB',data:blob},{tag:'OPA Q',data:enc.encode('opaque')},
    {tag:'EDIT',data:enc.encode(JSON.stringify({...profile,layout,rows:[{id:'a',japanese:'原文',note:'n'}]}))}];
  return E.makePack(parts);
}
const source=packFor(), parsed=E.importPack(source);
assert.equal(parsed.profile.table_length,80);
const rows=[{...parsed.rows[0],text:'Edited'},{id:'b',cue:1,start:20,end:30,text:'Second'}];
assert.throws(()=>E.exportPack(source,[{...rows[0],start:0,end:25},{...rows[1],start:20,end:30}]),/must not overlap/);
const out=E.exportPack(source,rows), result=E.importPack(out);
assert.equal(result.rows.length,2);
const blob=result.pack.get('BLOB'), view=new DataView(blob.buffer);
assert.equal(view.getUint32(16,false),4+2*76);
assert.equal(view.getUint32(20,false),blob.length-8);
for(const part of parsed.pack.parts.filter(p=>!['BLOB','EDIT'].includes(p.tag))) assert.deepEqual(result.pack.get(part.tag),part.data);
for(let i=0;i<parsed.pack.get('BLOB').length;i++) if(!(i>=4&&i<8)&&!(i>=12&&i<24)) assert.equal(blob[i],parsed.pack.get('BLOB')[i]);
const twice=E.exportPack(out,rows), twiceResult=E.importPack(twice);
assert.equal(twiceResult.rows.length,2);
assert.equal(new DataView(twiceResult.pack.get('BLOB').buffer).getUint32(20,false),twiceResult.pack.get('BLOB').length-8);

function corrupt(mutator) { const p=E.parsePack(source), b=p.get('BLOB').slice(); mutator(new DataView(b.buffer),b); p.parts.find(x=>x.tag==='BLOB').data=b; return E.makePack(p.parts); }
assert.throws(()=>E.importPack(corrupt(v=>v.setUint32(16,79,false))),/Invalid subtitle table|extent/);
assert.throws(()=>E.importPack(corrupt(v=>v.setUint32(20,999,false))),/BLOB size metadata/);
assert.throws(()=>E.importPack(corrupt(v=>v.setUint32(40,2))),/Invalid subtitle table/);
for(const offsets of [[4,12],[8,8],[44,12]]) assert.throws(()=>E.importPack(source,{...profile,blob_crc32:E.crc32(E.parsePack(source).get('BLOB')),table_length_offset:offsets[0],blob_size_offset:offsets[1]}),/offsets|table/);

const movieSource=packFor('roo-subtitles-v2'), movieRows=[{...E.importPack(movieSource).rows[0]}, {id:'c',cue:2,start:0,end:5,text:'x'}];
const movieProfile={...E.importPack(movieSource).profile,cue_ids:[1,2],blob_crc32:E.crc32(E.parsePack(movieSource).get('BLOB'))};
assert.throws(()=>E.exportPack(movieSource,movieRows,movieProfile,[{cue:1,mediaName:'folder/GAME_00.CPK'},{cue:2,mediaName:'other/game_00.cpk'}]),/collision/);
assert.throws(()=>E.exportPack(movieSource,movieRows,movieProfile,[{cue:1,mediaName:'folder/é.CPK'},{cue:2,mediaName:'GAME_01.CPK'}]),/invalid/);
const contracted = E.parsePack(movieSource);
const editPart = contracted.parts.find(p => p.tag === 'EDIT');
const contractedEdit = JSON.parse(new TextDecoder().decode(editPart.data));
contractedEdit.runtime_contract = {abi:1, renderer:'fake', layout:'roo-subtitles-v2',
  clock_hz:60, max_active_players:1, movies:['GAME_00.CPK']};
editPart.data = enc.encode(JSON.stringify(contractedEdit));
const contractedSource = E.makePack(contracted.parts);
const supportedRows = E.importPack(contractedSource).rows;
assert.throws(() => E.exportPack(contractedSource, supportedRows, undefined,
  [{cue:1,mediaName:'GAME_99.CPK'}]), /no declared support/);
const contractedExport = E.importPack(E.exportPack(contractedSource, supportedRows, undefined,
  [{cue:1,mediaName:'GAME_00.CPK'}]));
assert.deepEqual(contractedExport.profile.runtime_contract, contractedEdit.runtime_contract);
console.log('PASS: bounded subtitle extents, exports, preservation, corruption rejection, and movie name collisions');
