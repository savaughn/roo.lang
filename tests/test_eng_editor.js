/* Run with node tests/test_eng_editor.js. Fixtures contain no game data. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const E = require('../tools/editor/pack.js');
const enc = new TextEncoder();
const profile = {version:1,layout:'roo-subtitles-v1',pointer_offset:4,clock_hz:60};
function fixture(metadata = true) {
  const blob = new Uint8Array(8 + 32 + 4 + 76), view = new DataView(blob.buffer);
  view.setUint32(0,0x02800000,true); view.setUint32(4,blob.length-8,true);
  blob.set([0x12,0x34,0x56,0x78],8);view.setUint32(12,0x02800020);
  view.setUint32(40,1);view.setUint32(44,1);view.setUint32(48,5);view.setUint32(52,65);blob.set(enc.encode('Original'),56);
  const parts=[{tag:'MTCH',data:new Uint8Array(32)},{tag:'ENTR',data:new Uint8Array(24)},{tag:'BLOB',data:blob},{tag:'ZZZZ',data:enc.encode('unknown payload')},{tag:'FILE',data:enc.encode('opaque sector replacements')},{tag:'PTCH',data:enc.encode('opaque hooks')}];
  if(metadata)parts.push({tag:'EDIT',data:enc.encode(JSON.stringify({...profile,rows:[{id:'opening',japanese:'原文',note:'note'}]}))});
  return E.makePack(parts);
}
function fmapData() {
  const replacement = new Uint8Array(2048);
  for (let i = 0; i < replacement.length; i++) replacement[i] = i & 255;
  const data = new Uint8Array(24 + replacement.length), view = new DataView(data.buffer);
  view.setUint32(0,1,true);view.setUint32(4,400,true);view.setUint32(8,1,true);
  view.setUint32(12,24,true);view.setUint32(16,0x12345678,true);view.setUint32(20,E.crc32(replacement),true);
  data.set(replacement,24);return data;
}
const source=fixture(), imported=E.importPack(source);
assert.equal(imported.rows[0].text,'Original');assert.equal(imported.rows[0].original,'原文');
const rows=[{...imported.rows[0],text:'Edited|caption',start:7,end:70},{id:'new',cue:1,start:80,end:140,text:'Next',original:'追加',note:'draft'}];
const output=E.exportPack(source,rows), result=E.importPack(output);
assert.equal(result.rows.length,2);assert.equal(result.rows[0].text,'Edited|caption');assert.equal(result.rows[1].original,'追加');
for(const part of imported.pack.parts.filter(p=>!['BLOB','EDIT'].includes(p.tag)))assert.deepEqual(result.pack.get(part.tag),part.data);
const oldBlob=imported.pack.get('BLOB'),newBlob=result.pack.get('BLOB');
for(let i=0;i<oldBlob.length;i++)if(!(i>=4&&i<8)&&!(i>=12&&i<16))assert.equal(newBlob[i],oldBlob[i],`preserve BLOB byte ${i}`);
assert.equal(E.importPack(E.exportPack(output,rows)).rows[1].text,'Next');
assert.equal(E.importPack(E.exportPack(source,[])).rows.length,0);
assert.equal(E.importPack(E.exportPack(E.exportPack(source,[]),rows)).rows.length,2);
const legacy=fixture(false), legacyProfile={...profile,blob_crc32:E.crc32(E.parsePack(legacy).get('BLOB'))};
assert.equal(E.importPack(legacy).profile,null);assert.throws(()=>E.exportPack(legacy,rows),/matching runtime profile/);
assert.equal(E.importPack(legacy,legacyProfile).rows[0].text,'Original');
assert.equal(E.importPack(E.exportPack(legacy,rows,legacyProfile)).rows[0].text,'Edited|caption');
assert.throws(()=>E.importPack(legacy,{...legacyProfile,blob_crc32:0}),/does not match/);
assert.throws(()=>E.importPack(source,{...legacyProfile,pointer_offset:0xffffff}),/pointer offset/);
assert.throws(()=>E.exportPack(source,[{...rows[0],cue:2}]),/cue IDs/);
for(const bad of [{text:'é'},{text:'x'.repeat(29)},{text:'one|two|three'},{text:'bad\ntext'},{end:5},{cue:0},{start:-1},{end:4294967296}])assert.throws(()=>E.exportPack(source,[{...rows[0],...bad}]),/Subtitle/);
assert.equal(E.importPack(E.exportPack(source,Array.from({length:129},(_,i)=>({...rows[0],start:i*100,end:i*100+50})))).rows.length,129);
for(const mutate of [
 b=>new DataView(b.buffer).setUint16(4,2,true),
 b=>new DataView(b.buffer).setUint32(8,b.length-1,true),
 b=>new DataView(b.buffer).setUint32(16,0,true),
 b=>new DataView(b.buffer).setUint32(28,new DataView(b.buffer).getUint32(16,true),true),
 b=>b.set(enc.encode('MTCH'),24)
]){const b=source.slice();mutate(b);assert.throws(()=>E.importPack(b));}
const badPointer=E.parsePack(source);new DataView(badPointer.get('BLOB').buffer).setUint32(12,0x10000000);assert.throws(()=>E.importPack(E.makePack(badPointer.parts)),/outside the runtime/);
// v2 subtitle edits retain FMAP semantics, source CRCs, opaque sections and runtime bytes.
const v2Parts=E.parsePack(source).parts.filter(p=>!['FILE','EDIT'].includes(p.tag));
v2Parts.push({tag:'FMAP',data:fmapData()});
v2Parts.push({tag:'EDIT',data:enc.encode(JSON.stringify({...profile,cue_ids:[1],rows:[{id:'opening',japanese:'原文',note:'note'}]}))});
const v2Source=E.makePack(v2Parts,2),v2Imported=E.importPack(v2Source);
assert.equal(v2Imported.pack.version,2);
const v2Output=E.exportPack(v2Source,[{...v2Imported.rows[0],text:'Changed caption',end:75}]);
const v2Result=E.importPack(v2Output),v2Fmap=v2Result.pack.get('FMAP');
assert.equal(v2Result.pack.version,2);assert.equal(v2Result.rows[0].text,'Changed caption');
for(const tag of ['MTCH','ENTR','ZZZZ','PTCH'])assert.deepEqual(v2Result.pack.get(tag),v2Imported.pack.get(tag));
const beforeMap=E.parsePack(v2Source).get('FMAP'),afterMap=v2Fmap;
for(const offset of [0,4,8,16,20])assert.equal(new DataView(afterMap.buffer).getUint32(offset,true),new DataView(beforeMap.buffer).getUint32(offset,true));
const beforeMapView=new DataView(beforeMap.buffer),afterMapView=new DataView(afterMap.buffer);
assert.deepEqual(afterMap.slice(afterMapView.getUint32(12,true),afterMapView.getUint32(12,true)+2048),beforeMap.slice(beforeMapView.getUint32(12,true),beforeMapView.getUint32(12,true)+2048));
const v2Bytes=new Uint8Array(v2Output),v2View=new DataView(v2Bytes.buffer),sectionCount=v2View.getUint16(6,true);
let fmapOffset=0,fmapSize=0;for(let i=0;i<sectionCount;i++){const at=12+i*12;if(new TextDecoder().decode(v2Bytes.slice(at,at+4))==='FMAP'){fmapOffset=v2View.getUint32(at+4,true);fmapSize=v2View.getUint32(at+8,true);}}
const mapCount=v2View.getUint32(fmapOffset,true);for(let i=0;i<mapCount;i++){const dataOff=v2View.getUint32(fmapOffset+4+i*20+8,true);assert.equal((fmapOffset+dataOff)%512,0);}
assert.throws(()=>E.makePack([...v2Parts,{tag:'FILE',data:enc.encode('legacy')}],2),/cannot contain FILE/);
const replacementOffset=v2View.getUint32(fmapOffset+12,true);
for(const mutate of [
  b=>new DataView(b.buffer).setUint32(fmapOffset,513,true),
  b=>b[fmapOffset+replacementOffset]^=1,
  b=>new DataView(b.buffer).setUint32(fmapOffset+12,0xffffffff,true)
]){const b=v2Bytes.slice();mutate(b);assert.throws(()=>E.parsePack(b));}
assert.equal(fmapSize,v2Fmap.length);
// roo-subtitles-v2: a movie index follows the rows, so exports must name each cue's movie.
const movieProfile = {version:1,layout:'roo-subtitles-v2',pointer_offset:4,clock_hz:60,cue_ids:[1,2,3]};
function movieFixture() {
  const runtimeLength = 0x20 + 4 + 76 + 4 + 20, blob = new Uint8Array(8 + runtimeLength), view = new DataView(blob.buffer);
  view.setUint32(0,0x02800000,true); view.setUint32(4,runtimeLength,true); view.setUint32(12,0x02800020);
  const table = 8 + 0x20;
  view.setUint32(table,1); view.setUint32(table+4,1); view.setUint32(table+8,0); view.setUint32(table+12,5); blob.set(enc.encode('Original'),table+16);
  view.setUint32(table+80,1); view.setUint32(table+84,1); blob.set(enc.encode('GAME_00.CPK'),table+88);
  return E.makePack([{tag:'MTCH',data:new Uint8Array(32)},{tag:'ENTR',data:new Uint8Array(24)},{tag:'BLOB',data:blob},{tag:'EDIT',data:enc.encode(JSON.stringify({...movieProfile,rows:[{id:'opening',japanese:'',note:''}]}))}]);
}
const movieSource = movieFixture(), movieImported = E.importPack(movieSource);
assert.equal(movieImported.profile.layout,'roo-subtitles-v2');assert.equal(movieImported.rows[0].text,'Original');
const movieRows = [...movieImported.rows, {id:'next',cue:2,start:0,end:30,text:'Next',original:'',note:''}];
const movieTracks = [{cue:1,name:'Translation',mediaName:'CINEPAK/GAME_00.CPK'},{cue:2,name:'Translation',mediaName:'CINEPAK/game_01.cpk'}];
const movieOut = E.exportPack(movieSource, movieRows, undefined, movieTracks);
assert.deepEqual(E.importPack(movieOut).profile.movies.map(m=>m.name),['GAME_00.CPK','GAME_01.CPK']);
assert.ok(Buffer.from(E.parsePack(movieOut).get('BLOB')).includes(Buffer.from('GAME_01.CPK')));
// A movie with no subtitle rows is not indexed, even when its track exists.
assert.equal(E.importPack(E.exportPack(movieSource, movieImported.rows, undefined, [...movieTracks])).profile.movies.length,1);
assert.throws(()=>E.exportPack(movieSource, movieRows, undefined, undefined), /track metadata/);
assert.throws(()=>E.exportPack(movieSource, [...movieRows, {id:'x',cue:3,start:0,end:9,text:'x',original:'',note:''}], undefined, movieTracks), /no movie name/);
assert.throws(()=>E.exportPack(movieSource, movieRows, undefined, [{cue:1,mediaName:'CINEPAK/GAME_00.CPK'},{cue:2,mediaName:'CINEPAK/THIS_NAME_IS_TOO_LONG.CPK'}]), /longer than 15/);
// CLI fixtures for testing explicit legacy profiles and the GUI's import flow.
if(require.main===module && process.argv[2]) {fs.writeFileSync(process.argv[2],source);fs.writeFileSync(process.argv[2]+'.legacy.lang',legacy);}
console.log('PASS: .lang round trips, opaque sections, code preservation, legacy profiles, empty tables, limits, and malformed input');
module.exports = {fixture};
