'use strict';
let textSourceId = '', textRowId = null, textPage = 0;
const TEXT_PAGE_SIZE = 100;
function currentTextSource() { return (project.textSources || []).find(s => s.id === textSourceId); }
function currentTextRow() { return currentTextSource()?.rows.find(r => r.id === textRowId); }
function setWorkspace(name) {
  for (const key of ['movies','text']) {
    const active = key === name, button = $(key === 'movies' ? 'moviesTab' : 'textTab');
    button.setAttribute('aria-selected', String(active)); button.tabIndex = active ? 0 : -1;
  }
  $('moviePanel').hidden = name !== 'movies'; $('textPanel').hidden = name !== 'text';
  if (name === 'text') { $('video').pause(); renderText(); }
}
for (const [id,name] of [['moviesTab','movies'],['textTab','text']]) {
  $(id).onclick = () => setWorkspace(name);
  $(id).onkeydown = e => { if (['ArrowLeft','ArrowRight','Home','End'].includes(e.key)) {e.preventDefault();const next=e.key==='Home'?'movies':e.key==='End'?'text':name==='movies'?'text':'movies';setWorkspace(next);$(next==='movies'?'moviesTab':'textTab').focus();} };
}
function textOption(select, value, label) { const o=document.createElement('option');o.value=value;o.textContent=label;select.append(o); }
function renderText() {
  const sources = project.textSources || [], previousSource = textSourceId;
  if (!sources.some(s => s.id === textSourceId)) textSourceId = sources[0]?.id || '';
  if (previousSource !== textSourceId) {textRowId=null;textPage=0;$('textFile').value='';}
  $('textSource').replaceChildren();
  for (const s of sources) textOption($('textSource'),s.id,`${s.name} · ${s.identity}`);
  $('textSource').value=textSourceId;
  const file = $('textFile').value || '', files=[...new Set(currentTextSource()?.rows.map(r=>r.file) || [])].sort();
  $('textFile').replaceChildren();textOption($('textFile'),'','All files');
  for(const name of files)textOption($('textFile'),name,name);
  $('textFile').value=files.includes(file)?file:'';
  $('textEmpty').hidden=sources.some(s=>s.rows.length);
  $('exportText').disabled=$('exportTextCsv').disabled=!sources.length;
  renderTextRows();renderTextForm();
}
function matchingTextRows() {
  const query=$('textSearch').value.trim().toLocaleLowerCase(), file=$('textFile').value, state=$('textState').value;
  return (currentTextSource()?.rows || []).filter(r=>(!file||r.file===file)&&
    (state!=='untranslated'||!r.text.trim())&&(state!=='translated'||!!r.text.trim())&&
    (state!=='uncertain'||r.uncertain>0)&&(!query||[r.file,r.original,r.text,r.note].some(v=>v.toLocaleLowerCase().includes(query))));
}
function renderTextRows() {
  const rows=matchingTextRows(), source=currentTextSource(), translated=source?.rows.filter(r=>r.text.trim()).length || 0;
  textPage=Math.max(0,Math.min(textPage,Math.ceil(rows.length/TEXT_PAGE_SIZE)-1));
  $('textSummary').textContent=`${source?.rows.length || 0} lines · ${translated} translated · ${rows.length} match filters. Select a row for reading evidence and review notes.`;
  $('textPage').textContent=`Page ${textPage+1} / ${Math.max(1,Math.ceil(rows.length/TEXT_PAGE_SIZE))}`;
  $('textPrevious').disabled=textPage===0;$('textNext').disabled=(textPage+1)*TEXT_PAGE_SIZE>=rows.length;
  $('textRows').replaceChildren();
  for(const r of rows.slice(textPage*TEXT_PAGE_SIZE,(textPage+1)*TEXT_PAGE_SIZE)) {
    const tr=document.createElement('tr');tr.className=r.id===textRowId?'selected':'';
    const key=document.createElement('td'), b=document.createElement('button');b.textContent=`${r.file} · ${r.record} · ${r.line}`;
    b.onclick=()=>{textRowId=r.id;renderTextRows();renderTextForm();};key.append(b);tr.append(key);
    for(const value of [r.original,r.text || '—']){const td=document.createElement('td');td.textContent=value;tr.append(td);}
    $('textRows').append(tr);
  }
}
function renderTextForm() {
  const source=currentTextSource(), row=currentTextRow();$('gameTextForm').disabled=!row;
  $('textSelection').textContent=row?`${row.file} · record ${row.record} · line ${row.line}`:'Select a text line';
  for(const [id,key] of [['gameOriginal','original'],['gameEnglish','text'],['gameNote','note']]) $(id).value=row?.[key] || '';
  const evidence = {'edited':'Transcription edited by contributor; not independently verified.','glyph-reviewed':'Japanese transcription checked against the source glyph image; English translation drafted.','tentative':'Tentative transcription or translation; see notes for unresolved wording.'};
  $('readingEvidence').textContent=row?`${evidence[row.readingStatus] || 'Tentative macOS Vision OCR reading.'} ${row.uncertain} glyphs have weak or missing OCR votes. Compare with the original pixels.`:'';
  $('recordBytes').textContent=row?source.records.find(r=>r.file===row.file&&r.record===row.record)?.raw || '':'';
  $('glyphPreview').replaceChildren();
  if(!row)return;
  // Use short strips for wrapping; retain the exact source pixels, including spaces.
  for(let start=0;start<row.glyphs.length;start+=24){
    const glyphs=row.glyphs.slice(start,start+24), canvas=document.createElement('canvas');canvas.width=Math.max(1,glyphs.length)*16;canvas.height=16;
    canvas.style.width=`${canvas.width*2}px`;canvas.style.maxWidth='100%';canvas.style.height='auto';
    canvas.setAttribute('role','img');canvas.setAttribute('aria-label',`Original Japanese glyphs ${start+1}–${start+glyphs.length}`);
    const ctx=canvas.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,16);ctx.fillStyle='#000';
    // Contrast rendering keeps low/high palette indices distinct so shadows do
    // not fill the counters of kanji. These are diagnostic colors, not game RGB.
    glyphs.forEach((g,i)=>{if(g<0)return;const hex=source.glyphs[g];for(let y=0;y<16;y++)for(let x=0;x<16;x++){const v=parseInt(hex[y*16+x],16);if(v){ctx.fillStyle=v<8?'#000':'#bbb';ctx.fillRect(i*16+x,y,1,1);}}});
    $('glyphPreview').append(canvas);
  }
}
for(const id of ['textFile','textState'])$(id).onchange=()=>{textPage=0;renderTextRows();};
$('textSearch').oninput=()=>{textPage=0;renderTextRows();};
$('textSource').onchange=()=>{textSourceId=$('textSource').value;textRowId=null;textPage=0;$('textFile').value='';renderText();};
$('textPrevious').onclick=()=>{textPage--;renderTextRows();};$('textNext').onclick=()=>{textPage++;renderTextRows();};
for(const [id,key] of [['gameOriginal','original'],['gameEnglish','text'],['gameNote','note']]) {
  let editing=false;
  $(id).onblur=()=>{editing=false;renderTextRows();};
  $(id).oninput=()=>{const r=currentTextRow();if(!r||r[key]===$(id).value)return;if(!editing){checkpoint();editing=true;}r[key]=$(id).value;if(key==='original')r.readingStatus='edited';};
}
$('importText').onclick=()=>$('textDataFile').click();
$('textDataFile').onchange=run(async e=>{
  const file=e.target.files[0];e.target.value='';if(!file)return;
  const parsed=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await fileBytes(file,64*1024*1024)));
  const incoming=Array.isArray(parsed)?parsed:[parsed];
  const merged=TextData.merge(project.textSources || [],incoming,{mode:'import-edits'});
  if(merged.length>100)throw new Error('Too many text sources.');
  checkpoint();project.textSources=merged;renderText();notice('Text edits imported. Matching rows updated; other rows and movie tracks preserved. Save project to keep changes.');
});
$('exportText').onclick=()=>{download(cleanName(project.name)+'.text.json',JSON.stringify(project.textSources || [],null,2),'application/json');notice('Text JSON download requested. Includes original glyphs, records, translations and notes.');};
$('exportTextCsv').onclick=()=>{download(cleanName(project.name)+'.text.csv',TextData.csv(project.textSources || []),'text/csv;charset=utf-8');notice('Translation CSV download requested. Use text JSON or Save project for a complete editable backup.');};
renderText();
