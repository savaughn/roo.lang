/* Test the editing workflow without a browser or media decoder. */
'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const E=require('../tools/editor/pack.js');
class Element {
  constructor(){this.value='';this.children=[];this.style={};this.classList={toggle(){}};this.currentTime=0;this.duration=NaN;this.clientWidth=800;}
  append(...items){this.children.push(...items);}replaceChildren(...items){this.children=items;}setAttribute(){}removeAttribute(){}pause(){}load(){}focus(){}click(){}getBoundingClientRect(){return {left:0,right:800};}
}
const elements=new Map();
const context=vm.createContext({EngPack:E,TextData:require('../tools/editor/text-data.js'),document:{getElementById(id){if(!elements.has(id))elements.set(id,new Element());return elements.get(id);},createElement(){return new Element();},querySelectorAll(){return [];}},window:{addEventListener(){},removeEventListener(){}},TextDecoder,Uint8Array,Number,Math,JSON,Date,Set,Map,Blob,URL:{createObjectURL(){return 'blob:test';},revokeObjectURL(){}},crypto:{randomUUID(){return String(++counter);}},btoa:s=>Buffer.from(s,'binary').toString('base64'),atob:s=>Buffer.from(s,'base64').toString('binary'),setTimeout(){},confirm(){return true;}});
let counter=0;
vm.runInContext(fs.readFileSync(require.resolve('../tools/editor/editor.js'),'utf8'),context);
function get(code){return vm.runInContext(code,context);}
async function main(){
  const sample={format:'roo-project',version:1,name:'Test',media:[{id:'media1',name:'opening.mp4',duration:20}],tracks:[{id:'track1',mediaId:'media1',name:'English',cue:1,clockHz:60,enabled:true,subtitles:[]}],source:null,profile:null};
  context.sample=sample;get('reset(validateProject(sample))');
  assert.equal(get('project.tracks[0].reviewStatus'),undefined); // Legacy projects remain unmarked.
  get("project.tracks[0].reviewStatus='complete';render()");
  assert.equal(get('validateProject(JSON.parse(JSON.stringify(project))).tracks[0].reviewStatus'),'complete');
  const review=elements.get('tracks').children[0].children[0].children.find(e=>e.children?.some(o=>o.value==='needs-verification'));
  review.value='needs-verification';review.onchange();
  assert.equal(get('project.tracks[0].reviewStatus'),'needs-verification');
  await elements.get('undo').onclick();assert.equal(get('project.tracks[0].reviewStatus'),'complete');
  assert.throws(()=>get("validateProject({...project,tracks:[{...project.tracks[0],reviewStatus:'invalid'}]})"),/Invalid track review status/);
  elements.get('addSubtitle').onclick();elements.get('text').value='A caption';elements.get('text').oninput();
  assert.equal(get('project.tracks[0].subtitles[0].text'),'A caption');
  get('seek(1)');assert.equal(elements.get('captions').textContent,'A caption');
  get('seek(2)');assert.equal(elements.get('captions').textContent,''); // exclusive end
  elements.get('end').value='180';await elements.get('end').onchange();assert.equal(get('subtitle().end'),180);
  elements.get('deleteSubtitle').onclick();assert.equal(get('project.tracks[0].subtitles.length'),0);
  await elements.get('undo').onclick();assert.equal(get('project.tracks[0].subtitles.length'),1);
  assert.equal(get('validateProject(JSON.parse(JSON.stringify(project))).name'),'Test');
  assert.throws(()=>get('validateProject({...project, tracks:[{...project.tracks[0],clockHz:0}]})'),/Invalid project track/);
  context.fixtureBytes=require('./test_eng_editor.js').fixture();
  get('const imported = EngPack.importPack(fixtureBytes); const p=tracksFromImport(imported);p.source=bytesToBase64(fixtureBytes);reset(p)');
  assert.equal(get('project.tracks[0].subtitles[0].text'),'Original');
  await elements.get('exportPack').onclick();
  assert.match(elements.get('status').textContent,/Edited .eng download requested/);
  get('project.tracks[0].clockHz=30');await elements.get('exportPack').onclick();assert.match(elements.get('status').textContent,/Clock Hz must match/);
  get('project.tracks[0].clockHz=60;project.tracks[0].subtitles.push({...project.tracks[0].subtitles[0],id:"duplicate"})');await elements.get('exportPack').onclick();assert.match(elements.get('status').textContent,/overlapping/);
  get('reset(freshProject())');
  context.discovery={name:'Discovered game',source:'/local/game.zip',identity:'TEST',warnings:[],media:[{name:'MOVIES/INTRO.CPK',cacheKey:'a'.repeat(32),duration:30,previewReady:true,location:{fad:170}}]};
  get('applyGameImport(discovery)');
  assert.equal(get('project.media.length'),1);
  assert.equal(get('project.tracks.length'),1);
  get('applyGameImport(discovery)');
  assert.equal(get('project.media.length'),1); // Reimport reconnects, never duplicates.
  get('attachRuntime(EngPack.importPack(fixtureBytes),fixtureBytes)');
  assert.equal(get('project.media[0].name'),'MOVIES/INTRO.CPK');
  assert.equal(get('project.tracks.length'),2); // Runtime import preserves discovered movies.
  assert.equal(get('validateProject(JSON.parse(JSON.stringify(project))).media[0].cacheKey'),'a'.repeat(32));
  if(process.argv[2]){context.savedProject=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));get('reset(validateProject(savedProject))');assert.ok(get('project.media.length')>0);assert.ok(get('sourcePack.length')>0);console.log('PASS: prepared project with',get('project.media.length'),'movies and',get('project.tracks.reduce((n,t)=>n+t.subtitles.length,0)'),'subtitles');}
  console.log('PASS: project validation, track editing, exclusive caption timing, deletion/undo, pack import/export, and export guards');
}
main().catch(e=>{console.error(e);process.exitCode=1;});
