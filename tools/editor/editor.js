'use strict';
const $ = id => document.getElementById(id);
let project = freshProject(), mediaId = null, trackId = null, subtitleId = null, dirty = false;
let history = [], sourcePack = null, packProfile = null;
let exporting = false;
const MAX_PACK_BYTES = 32 * 1024 * 1024;
const MAX_PACK_BASE64 = 4 * Math.ceil(MAX_PACK_BYTES / 3);
const attached = new Map();
function uid() { return globalThis.crypto?.randomUUID?.() || `${Date.now()}_${Math.random().toString(36).slice(2)}`; }
function freshProject() { return {format: 'roo-project', version: 1, name: 'Untitled project', media: [], tracks: [], textSources: [], source: null, profile: null}; }
function media() { return project.media.find(m => m.id === mediaId); }
function track() { return project.tracks.find(t => t.id === trackId); }
function subtitle() { return track()?.subtitles.find(s => s.id === subtitleId); }
function notice(message, error = false) { $('status').textContent = message; $('status').classList.toggle('error', error); }
function run(fn) { return async (...args) => { try { await fn(...args); } catch (e) { notice(e.message, true); } }; }
function bytesToBase64(bytes) { let s = ''; for (let i = 0; i < bytes.length; i += 16384) s += String.fromCharCode(...bytes.subarray(i, i + 16384)); return btoa(s); }
function base64ToBytes(s) { return Uint8Array.from(atob(s), c => c.charCodeAt(0)); }
function checkpoint() { history.push(JSON.stringify(project)); while (history.length > 1 && (history.length > 80 || history.reduce((n,s)=>n+s.length*2,0) > 64*1024*1024)) history.shift(); dirty = true; updateActions(); }
function updateActions() {
  $('dirty').textContent = dirty ? 'Unsaved changes' : 'No unsaved changes';
  $('undo').disabled = !history.length; $('exportPack').disabled = exporting || !sourcePack || !packProfile;
  $('attach').disabled = !media(); $('addTrack').disabled = !media(); $('addSubtitle').disabled = !track();
  document.title = `${dirty ? '• ' : ''}${project.name} — roo.lang`;
}
function download(name, data, type) {
  const url = URL.createObjectURL(new Blob([data], {type})), a = document.createElement('a');
  a.href = url; a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(url), 30000);
}
function cleanName(s) { return s.replace(/[<>:"/\\|?*\x00-\x1f]/g, '_') || 'project'; }
function canReplace() { return !dirty || confirm('Discard unsaved project changes? Save the project first to keep them.'); }
function releaseMedia() { for (const a of attached.values()) URL.revokeObjectURL(a.url); attached.clear(); }
function reset(next) {
  releaseMedia(); project = next; history = []; dirty = false;
  sourcePack = project.source ? base64ToBytes(project.source) : null;
  packProfile = sourcePack ? EngPack.importPack(sourcePack, project.profile).profile : null;
  mediaId = project.media[0]?.id || null; trackId = project.tracks.find(t => t.mediaId === mediaId)?.id || null; subtitleId = null;
  $('projectName').value = project.name; connectCachedMedia(); loadVideo(); render();
}
function selectedMedia(id) { mediaId = id; trackId = project.tracks.find(t => t.mediaId === id)?.id || null; subtitleId = null; loadVideo(); render(); }
function loadVideo() {
  const video = $('video'), item = attached.get(mediaId); video.pause(); $('scrub').value = 0;
  if (item) { video.src = item.url; $('empty').hidden = true; }
  else { video.removeAttribute('src'); video.load(); $('empty').hidden = false; $('empty').textContent = media() ? `Attach “${media().name}” to preview. Media files are stored separately from the project.` : 'Import a game to discover its movies.'; }
  $('videoStatus').textContent = media()?.previewError || 'Local preview · drag subtitle blocks to move them, or drag their edges to resize.';
  $('captions').textContent = ''; tick();
}
function totalSeconds() {
  const m = media(); let duration = m?.duration || 60;
  for (const t of project.tracks.filter(t => t.mediaId === mediaId)) for (const s of t.subtitles) duration = Math.max(duration, s.end / t.clockHz);
  return Math.max(1, duration);
}
const reviewStatuses = {unmarked: 'Unmarked', complete: 'Complete', 'needs-verification': 'Needs verification'};
function reviewBadge(status) {
  const badge = document.createElement('span'); badge.className = `reviewBadge ${status}`;
  badge.textContent = status === 'complete' ? '✓' : '⚠';
  badge.title = reviewStatuses[status]; badge.setAttribute('aria-label', reviewStatuses[status]); return badge;
}
function render() {
  $('mediaList').replaceChildren();
  project.media.forEach(m => { const b = document.createElement('button'); b.className = 'mediaItem' + (m.id === mediaId ? ' selected' : ''); b.textContent = m.name; const reviews = project.tracks.filter(t => t.mediaId === m.id); const status = reviews.some(t => t.reviewStatus === 'needs-verification') ? 'needs-verification' : reviews.length && reviews.every(t => t.reviewStatus === 'complete') ? 'complete' : 'unmarked'; if(status !== 'unmarked') b.append(reviewBadge(status)); const detail = document.createElement('small'); detail.textContent = attached.has(m.id) ? 'VIDEO ATTACHED' : 'VIDEO NOT ATTACHED'; b.append(detail); b.onclick = () => selectedMedia(m.id); $('mediaList').append(b); });
  $('packInfo').textContent = sourcePack ? (packProfile ? `Runtime attached · ${packProfile.layout} · ${packProfile.clock_hz} clock frames/s. Export preserves its hooks and other sections.` : 'Pack imported for inspection. No supported editing metadata. Load a matching runtime profile to edit subtitles.') : 'No runtime attached. Save this project for editing, or import a compatible .lang pack as your runtime starting point.';
  renderTimeline(); renderForm(); updateActions(); tick();
  if (typeof renderText === 'function') renderText();
}
function renderTimeline() {
  const host = $('tracks'); host.replaceChildren(); const duration = totalSeconds(); $('scrub').max = duration;
  for (const t of project.tracks.filter(t => t.mediaId === mediaId)) {
    const row = document.createElement('div'); row.className = 'track';
    const controls = document.createElement('div'); controls.className = 'trackControls';
    const name = document.createElement('input'); name.className = 'trackName'; name.value = t.name; name.setAttribute('aria-label', 'Track name');
    name.onchange = () => { checkpoint(); t.name = name.value; };
    controls.append(name);
    const review = document.createElement('select'); review.setAttribute('aria-label', 'Track review status');
    for(const [value, label] of Object.entries(reviewStatuses)) { const option = document.createElement('option'); option.value = value; option.textContent = label; option.selected = value === (t.reviewStatus || 'unmarked'); review.append(option); }
    review.onchange = () => { checkpoint(); t.reviewStatus = review.value; render(); };
    if(t.reviewStatus && t.reviewStatus !== 'unmarked') controls.append(reviewBadge(t.reviewStatus));
    controls.append(review);
    const movie = document.createElement('select'); movie.setAttribute('aria-label', 'Track movie');
    for (const m of project.media) {const option=document.createElement('option');option.value=m.id;option.textContent=m.name;option.selected=m.id===t.mediaId;movie.append(option);}
    movie.onchange=()=>{checkpoint();const previous=project.media.find(m=>m.id===t.mediaId);t.mediaId=movie.value;if(previous?.runtimePlaceholder&&!project.tracks.some(x=>x.mediaId===previous.id))project.media=project.media.filter(m=>m.id!==previous.id);selectedMedia(t.mediaId);};controls.append(movie);
    for (const [label, key] of [['Cue', 'cue'], ['Clock Hz', 'clockHz']]) {
      const l = document.createElement('label'); l.textContent = label; const input = document.createElement('input'); input.type = 'number'; input.min = key === 'cue' ? 1 : 0.001; input.max = key === 'cue' ? 4294967295 : 1000; input.step = key === 'cue' ? 1 : 'any'; input.value = t[key];
      input.onchange = run(() => { const n = Number(input.value); if (!Number.isFinite(n) || n <= 0 || (key === 'cue' && (!Number.isInteger(n) || n > 0xffffffff)) || (key === 'clockHz' && n > 1000)) throw new Error('Enter a valid cue ID or clock rate.'); checkpoint(); t[key] = n; render(); }); l.append(input); controls.append(l);
    }
    const enabledLabel = document.createElement('label'); const enabled = document.createElement('input'); enabled.type = 'checkbox'; enabled.checked = t.enabled; enabled.onchange = () => { checkpoint(); t.enabled = enabled.checked; tick(); }; enabledLabel.append(enabled, 'Preview / export'); controls.append(enabledLabel);
    const remove = document.createElement('button'); remove.textContent = 'Remove'; remove.onclick = () => { checkpoint(); project.tracks = project.tracks.filter(x => x.id !== t.id); if (trackId === t.id) { trackId = null; subtitleId = null; } render(); notice('Track removed. Undo restores it.'); }; controls.append(remove);
    const lane = document.createElement('div'); lane.className = 'lane'; lane.setAttribute('aria-label', t.name + ' timeline');
    lane.onclick = e => { if (e.target === lane) { trackId = t.id; subtitleId = null; seek((e.clientX - lane.getBoundingClientRect().left) / lane.clientWidth * duration); renderForm(); updateActions(); renderList(); } };
    for (const s of t.subtitles) {
      const clip = document.createElement('button'); clip.className = 'clip' + (s.id === subtitleId && t.id === trackId ? ' selected' : ''); clip.textContent = s.text.replaceAll('|', ' / ') || '(empty subtitle)'; clip.title = `${s.start}–${s.end} clock frames. Drag to move; drag an edge to resize.`;
      clip.style.left = `${100 * s.start / t.clockHz / duration}%`; clip.style.width = `${100 * (s.end - s.start) / t.clockHz / duration}%`;
      clip.onclick = () => { trackId = t.id; subtitleId = s.id; seek(s.start / t.clockHz); renderForm(); updateActions(); };
      clip.onpointerdown = e => startDrag(e, t, s, clip, lane, duration); lane.append(clip);
    }
    const head = document.createElement('div'); head.className = 'playhead'; lane.append(head); row.append(controls, lane); host.append(row);
  }
  renderList();
}
function renderList() {
  const host = $('subtitleList'); host.replaceChildren(); const t = track(); if (!t) return;
  const table = document.createElement('table'), head = document.createElement('thead');
  const tr = document.createElement('tr'); for (const text of ['Clock frames', t.name]) { const th = document.createElement('th'); th.textContent = text; tr.append(th); } head.append(tr); table.append(head);
  const body = document.createElement('tbody');
  for (const s of [...t.subtitles].sort((a,b) => a.start - b.start)) { const row = document.createElement('tr'), time = document.createElement('td'), text = document.createElement('td'), button = document.createElement('button'); time.textContent = `${s.start} → ${s.end}`; button.textContent = s.text.replaceAll('|',' / ') || '(empty subtitle)'; button.onclick = () => { subtitleId = s.id; seek(s.start / t.clockHz); renderForm(); }; text.append(button); row.append(time, text); body.append(row); }
  table.append(body); host.append(table);
}
function renderForm() {
  const s = subtitle(); $('subtitleForm').disabled = !s; $('noSelection').hidden = !!s;
  for (const key of ['text','start','end','original','note']) $(key).value = s?.[key] ?? '';
}
function seek(seconds) { if (attached.has(mediaId) && Number.isFinite($('video').duration)) $('video').currentTime = Math.max(0, Math.min(seconds, $('video').duration)); $('scrub').value = seconds; tick(seconds); }
function tick(forced) {
  const time = forced ?? (attached.has(mediaId) ? $('video').currentTime : Number($('scrub').value));
  $('scrub').value = time; $('time').textContent = `${time.toFixed(3)} s · frame ${Math.floor(time * (track()?.clockHz || 60))}`;
  const captions = [];
  for (const t of project.tracks.filter(t => t.mediaId === mediaId && t.enabled)) { const frame = Math.floor(time * t.clockHz + 1e-6); for (const s of t.subtitles) if (s.start <= frame && frame < s.end) captions.push(s.text.replaceAll('|', '\n')); }
  $('captions').textContent = captions.join('\n');
  document.querySelectorAll('.playhead').forEach(h => h.style.left = `${Math.min(100, 100 * time / totalSeconds())}%`);
}
function startDrag(e, t, s, clip, lane, duration) {
  if (e.button !== 0) return;
  const bounds = clip.getBoundingClientRect(), mode = e.clientX - bounds.left < 8 ? 'start' : bounds.right - e.clientX < 8 ? 'end' : 'move';
  const x = e.clientX, start = s.start, end = s.end; let moved = false;
  function move(event) {
    const delta = Math.round((event.clientX - x) / lane.clientWidth * duration * t.clockHz);
    if (!moved && Math.abs(event.clientX - x) < 3) return;
    if (!moved) { checkpoint(); moved = true; trackId = t.id; subtitleId = s.id; }
    if (mode === 'start') s.start = Math.max(0, Math.min(end - 1, start + delta));
    else if (mode === 'end') s.end = Math.max(start + 1, end + delta);
    else { s.start = Math.max(0, start + delta); s.end = s.start + end - start; }
    clip.style.left = `${100 * s.start / t.clockHz / duration}%`; clip.style.width = `${100 * (s.end - s.start) / t.clockHz / duration}%`; renderForm(); tick();
  }
  function up() { window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up); if (moved) { clip.onclick = null; renderTimeline(); renderForm(); } }
  window.addEventListener('pointermove', move); window.addEventListener('pointerup', up, {once:true});
}
function addMedia(file) { const m = {id: uid(), name: file.name, duration: 60}; project.media.push(m); attached.set(m.id, {url: URL.createObjectURL(file), name: file.name}); return m; }
function addTrack(m, cue) { const t = {id: uid(), mediaId: m.id, name: 'Translation', cue, clockHz: packProfile?.clock_hz || 60, enabled: true, subtitles: []}; project.tracks.push(t); return t; }
function validateProject(p) {
  if (p.format !== 'roo-project' || p.version !== 1 || typeof p.name !== 'string' || !Array.isArray(p.media) || !Array.isArray(p.tracks) || p.media.length > 1000 || p.tracks.length > 1000) throw new Error('Unsupported project file.');
  if (p.textSources === undefined) p.textSources = [];
  if (!Array.isArray(p.textSources) || p.textSources.length > 100) throw new Error('Invalid project text sources.');
  const sourceIds = new Set();
  for (const source of p.textSources) { TextData.validate(source); if(sourceIds.has(source.id)) throw new Error('Duplicate text source.'); sourceIds.add(source.id); }
  const ids = new Set();
  for (const m of p.media) { if (typeof m.id !== 'string' || ids.has(m.id) || typeof m.name !== 'string' || !Number.isFinite(m.duration) || m.duration <= 0) throw new Error('Invalid project media.'); ids.add(m.id); }
  for (const m of p.media) if (m.cacheKey !== undefined && !/^[a-f0-9]{32}$/.test(m.cacheKey)) throw new Error('Invalid cached media reference.');
  const tids = new Set();
  for (const t of p.tracks) {
    if (typeof t.id !== 'string' || tids.has(t.id) || !ids.has(t.mediaId) || typeof t.name !== 'string' || typeof t.enabled !== 'boolean' || !Number.isInteger(t.cue) || t.cue < 1 || t.cue > 0xffffffff || !Number.isFinite(t.clockHz) || t.clockHz <= 0 || t.clockHz > 1000 || !Array.isArray(t.subtitles) || t.subtitles.length > 10000) throw new Error('Invalid project track.');
    if(t.reviewStatus !== undefined && !Object.hasOwn(reviewStatuses, t.reviewStatus)) throw new Error('Invalid track review status.');
    tids.add(t.id); const sids = new Set();
    for (const s of t.subtitles) { if (typeof s.id !== 'string' || sids.has(s.id) || !Number.isInteger(s.start) || !Number.isInteger(s.end) || s.start < 0 || s.end <= s.start || s.end > 0xffffffff || !['text','original','note'].every(k => typeof s[k] === 'string')) throw new Error('Invalid project subtitle.'); sids.add(s.id); }
  }
  if (p.source != null) { if (typeof p.source !== 'string' || p.source.length > MAX_PACK_BASE64) throw new Error('Invalid source pack.'); const bytes = base64ToBytes(p.source); if (bytes.length > MAX_PACK_BYTES) throw new Error('Invalid source pack.'); EngPack.importPack(bytes, p.profile); }
  return p;
}
async function fileBytes(file, max) { if (file.size > max) throw new Error('File is too large.'); return new Uint8Array(await file.arrayBuffer()); }
function tracksFromImport(imported) {
  const p = freshProject();
  for (const cue of new Set(imported.rows.map(r => r.cue))) {
    const meta = imported.profile.tracks?.find(t => t.cue === cue), m = {id:uid(), name: typeof meta?.mediaName === 'string' ? meta.mediaName : `Movie cue ${cue}`, duration:60}; p.media.push(m);
    p.tracks.push({id:uid(), mediaId:m.id, name:typeof meta?.name === 'string' ? meta.name : 'Translation', cue, clockHz:imported.profile.clock_hz, enabled:true, subtitles:imported.rows.filter(r => r.cue === cue).map(r => ({...r, id:uid()}))});
  }
  return p;
}
function attachRuntime(imported, bytes, profile = null) {
  checkpoint();
  project.source=bytesToBase64(bytes);project.profile=profile;
  sourcePack=bytes;packProfile=imported.profile;
  project.tracks=project.tracks.filter(t=>!t.runtimeTrack);
  project.media=project.media.filter(m=>!m.runtimePlaceholder||project.tracks.some(t=>t.mediaId===m.id));
  const incoming=tracksFromImport(imported);
  for(const t of incoming.tracks){
    const placeholder=incoming.media.find(m=>m.id===t.mediaId);
    let target=project.media.find(m=>m.name===placeholder.name);
    if(!target){target={...placeholder,runtimePlaceholder:true};project.media.push(target);}
    t.mediaId=target.id;t.runtimeTrack=true;project.tracks.push(t);mediaId=target.id;trackId=t.id;subtitleId=null;
  }
  connectCachedMedia();loadVideo();render();
}
$('new').onclick = () => { if (canReplace()) { reset(freshProject()); notice('New project. Import videos to begin.'); } };
for (const [button, input] of [['open','projectFile'],['importPack','packFile'],['profile','profileFile'],['importVideo','videoFiles'],['attach','attachFile']]) $(button).onclick = () => $(input).click();
$('save').onclick = () => { download(cleanName(project.name) + '.roo.json', JSON.stringify(project,null,2), 'application/json'); dirty = false; updateActions(); notice('Project download requested. Imported game previews reconnect from the local cache on reopen.'); };
$('projectName').onchange = () => { checkpoint(); project.name = $('projectName').value.trim() || 'Untitled project'; updateActions(); };
$('projectFile').onchange = run(async e => { const file = e.target.files[0]; e.target.value = ''; if (!file || !canReplace()) return; const p = validateProject(JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await fileBytes(file,64*1024*1024)))); reset(p); notice('Project opened. Cached game previews reconnected; manually added files may need reattaching.'); });
$('packFile').onchange = run(async e => {
  const file = e.target.files[0]; e.target.value = ''; if (!file) return;
  const bytes = await fileBytes(file,MAX_PACK_BYTES), imported = EngPack.importPack(bytes);
  if(sourcePack&&!confirm('Replace the attached runtime and its imported translation tracks? Other media and tracks will be kept.'))return;
  attachRuntime(imported,bytes);
  if(project.name==='Untitled project'){project.name=file.name.replace(/\.(lang|eng)$/i,'');$('projectName').value=project.name;updateActions();}
  notice(imported.profile ? 'Pack attached. Use the track movie selector to connect its subtitles to an imported movie.' : `Pack sections: ${imported.pack.parts.map(s => s.tag).join(', ')}. Load a matching runtime profile to edit.`);
});
$('profileFile').onchange = run(async e => {
  const file = e.target.files[0]; e.target.value = ''; if (!file) return; if (!sourcePack) throw new Error('Import the legacy pack first.');
  if (project.tracks.some(t=>t.runtimeTrack) && !confirm('Reload the runtime translation tracks? Save your project first to keep their edits.')) return;
  const profile = JSON.parse(new TextDecoder().decode(await fileBytes(file,1024*1024))), imported = EngPack.importPack(sourcePack,profile);
  attachRuntime(imported,sourcePack,profile);notice('Matching runtime profile loaded. Choose the matching movie in each imported track’s movie selector.');
});
$('videoFiles').onchange = e => { const files = [...e.target.files]; e.target.value=''; if (!files.length) return; checkpoint(); for (const file of files) { const m = addMedia(file); const used = project.tracks.map(t => t.cue); let cue=1; while (used.includes(cue)) cue++; const t = addTrack(m,cue); mediaId=m.id;trackId=t.id;subtitleId=null; } loadVideo();render();notice('Videos imported. Clock Hz is the runtime timing clock, which may differ from the video frame rate.'); };
$('attachFile').onchange = e => { const file=e.target.files[0];e.target.value='';if (!file || !media()) return; const old = attached.get(mediaId); if(old)URL.revokeObjectURL(old.url);attached.set(mediaId,{url:URL.createObjectURL(file),name:file.name});loadVideo();render();notice('Video attached. Check that it matches this movie cue.'); };
$('addTrack').onclick = () => { if (!media()) return;checkpoint();const t=addTrack(media(),track()?.cue || 1);trackId=t.id;subtitleId=null;render(); };
$('addSubtitle').onclick = () => { const t=track();if(!t)return;checkpoint();const start=Math.floor(Number($('scrub').value)*t.clockHz);const s={id:uid(),start,end:start+Math.round(2*t.clockHz),text:'',original:'',note:''};t.subtitles.push(s);subtitleId=s.id;render();$('text').focus(); };
for (const key of ['text','original','note']) $(key).oninput = () => { const s=subtitle();if(!s)return;checkpoint();s[key]=$(key).value;renderTimeline();tick(); };
for (const key of ['start','end']) $(key).onchange = run(() => { const s=subtitle();if(!s)return;const n=Number($(key).value);if(!Number.isInteger(n)||n<0||n>0xffffffff||(key==='start'?n>=s.end:n<=s.start)) {renderForm();throw new Error('End frame must be greater than start frame.');}checkpoint();s[key]=n;renderTimeline();tick(); });
for(const [button,key] of [['setStart','start'],['setEnd','end']]) $(button).onclick=run(() => {const s=subtitle(),t=track();if(!s)return;const n=Math.floor(Number($('scrub').value)*t.clockHz);if(key==='start'?n>=s.end:n<=s.start)throw new Error('Move the playhead so the subtitle ends after it starts.');checkpoint();s[key]=n;render();});
$('deleteSubtitle').onclick=()=>{const t=track();if(!subtitle())return;checkpoint();t.subtitles=t.subtitles.filter(s=>s.id!==subtitleId);subtitleId=null;render();};
$('scrub').oninput=()=>seek(Number($('scrub').value));
$('stepBack').onclick=()=>seek(Math.max(0,Number($('scrub').value)-1/(track()?.clockHz||60)));
$('stepForward').onclick=()=>seek(Number($('scrub').value)+1/(track()?.clockHz||60));
$('video').ontimeupdate=()=>tick();
$('video').onloadedmetadata=()=>{if(media()&&Number.isFinite($('video').duration)&&$('video').duration>0){if(!media().cacheKey&&Math.abs(media().duration-$('video').duration)>.001){checkpoint();media().duration=$('video').duration;}renderTimeline();tick();$('videoStatus').textContent='Drag subtitle blocks to move them; drag their edges to resize. Use clock frames for precise timing.';}};
$('video').onerror=()=>{if(attached.has(mediaId)){$('empty').hidden=false;$('empty').textContent=media()?.cacheKey?'Cached preview unavailable. Import the game again to regenerate it.':'This browser cannot decode the video. Use Import game on its folder to generate a preview.';}};
$('undo').onclick=run(()=>{if(!history.length)return;project=JSON.parse(history.pop());sourcePack=project.source?base64ToBytes(project.source):null;packProfile=sourcePack?EngPack.importPack(sourcePack,project.profile).profile:null;dirty=true;$('projectName').value=project.name;if(!media()) {mediaId=project.media[0]?.id||null;loadVideo();}if(!track())trackId=project.tracks.find(t=>t.mediaId===mediaId)?.id||null;render();});
$('exportProgressDialog').addEventListener('cancel',e=>e.preventDefault());
$('exportPack').onclick=async()=>{
  if(exporting)return;
  exporting=true;updateActions();$('exportProgressDialog').showModal();
  try{
  await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
  const active=project.tracks.filter(t=>t.enabled), rows=[];
  for(const t of active){if(t.clockHz!==packProfile.clock_hz)throw new Error('Track Clock Hz must match the imported runtime before exporting.');for(const s of t.subtitles)rows.push({...s,cue:t.cue});}
  rows.sort((a,b)=>a.cue-b.cue||a.start-b.start);
  const rowErrors=[];
  for(const row of rows){try{EngPack.validateRows([row]);}catch(e){rowErrors.push(`Cue ${row.cue}, frame ${row.start}: ${e.message.replace(/^Subtitle 1: /,'')}`);}}
  if(rowErrors.length)throw new Error(rowErrors.join('\n'));
  for(let i=1;i<rows.length;i++)if(rows[i].cue===rows[i-1].cue&&rows[i].start<rows[i-1].end)throw new Error('Enabled tracks contain overlapping subtitles for the same cue. Disable alternate language tracks before exporting.');
  const metadata=active.filter(t=>t.subtitles.length).map(t=>({cue:t.cue,name:t.name,mediaName:project.media.find(m=>m.id===t.mediaId).name}));
  let result=EngPack.exportPack(sourcePack,rows,project.profile,metadata);
  const textSources=project.textSources || [], hasText=textSources.some(s=>s.rows.some(r=>r.text.trim()));
  const filename=cleanName(project.name)+'.lang';
  if(hasText){
    if(!project.game?.source)throw new Error('Import the matching game image before exporting game text.');
    notice('Building game text and validating the combined pack against the local disc…');
      const response=await api('export',{pack:bytesToBase64(result),textSources,source:project.game.source});
      result=base64ToBytes(response.pack);EngPack.importPack(result);
      download(filename,result,'application/octet-stream');
      notice(`Combined .lang downloaded: ${rows.length} subtitles and ${response.audit.translatedRows} text rows in ${response.audit.files.length} files. Requires firmware with v2 FMAP support. ${response.audit.longRows} text runs exceed 17 tiles; check in-game layout.`);
  }else{download(filename,result,'application/octet-stream');notice('Edited .lang download requested. Validate it against the matching disc image before hardware use.');}
}catch(e){$('exportProgressDialog').close();notice(e.message,true);$('exportErrorDetails').textContent=e.message;$('exportErrorDialog').showModal();}finally{if($('exportProgressDialog').open)$('exportProgressDialog').close();exporting=false;updateActions();}};
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue='';}});
window.addEventListener('keydown',e=>{if((e.metaKey||e.ctrlKey)&&e.key==='s'){e.preventDefault();$('save').click();}});
render();

// Game discovery and conversion run locally in the Python host. Session URLs
// are rebuilt on open; projects retain cache keys, never expiring server URLs.
const hosted = globalThis.location?.protocol === 'http:';
let importing = false;
async function api(route, body) {
  if (!hosted) throw new Error('Launch python3 tools/translation_gui.py to enable game import.');
  const response = await fetch(`api/${route}`, body === undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Local importer request failed.');
  return data;
}
function connectCachedMedia() {
  if (!hosted) return;
  for (const m of project.media) {
    if (/^[a-f0-9]{32}$/.test(m.cacheKey || '') && m.previewReady && !attached.has(m.id)) {
      attached.set(m.id, {url:new URL(`media/${m.cacheKey}.mp4`, location.href).href,name:m.name});
    }
  }
}
function applyGameImport(result) {
  const textSources = TextData.merge(project.textSources || [], result.textSources || []);
  checkpoint();
  project.textSources = textSources;
  project.game = {name:result.name,source:result.source,identity:result.identity};
  if (project.name === 'Untitled project') {project.name=result.name;$('projectName').value=project.name;}
  let first = null;
  for (const item of result.media) {
    let m = project.media.find(m => m.cacheKey === item.cacheKey);
    if (m) {Object.assign(m,{previewReady:item.previewReady,previewError:item.error || ''});}
    else {
      m = {id:uid(),name:item.name,duration:item.duration,cacheKey:item.cacheKey,previewReady:item.previewReady,previewError:item.error || '',location:item.location};
      project.media.push(m);
      const used = project.tracks.map(t=>t.cue);let cue=1;while(used.includes(cue))cue++;
      addTrack(m,cue);
    }
    first ||= m;
  }
  connectCachedMedia();
  if (first) selectedMedia(first.id); else render();
  notice(`${result.identity || result.name}: ${(result.textSources || []).reduce((n,s)=>n+s.rows.length,0)} text lines, ${result.media.length} media files discovered, ${result.media.filter(m=>m.previewReady).length} previews ready. ${result.warnings.join(' ')}`,result.media.some(m=>!m.previewReady));
}
async function followImport(jobId) {
  importing=true;$('importGame').disabled=true;
  try {
    while(true) {
      const job = await api(`jobs/${jobId}`);notice(job.message || 'Importing game…');
      if(job.state==='complete'){applyGameImport(job.result);return;}
      if(job.state==='failed')throw new Error(job.message);
      if(job.state==='choose') {
        $('gameChoices').replaceChildren();
        for(const path of job.candidates){const button=document.createElement('button');button.textContent=path;button.onclick=run(()=>beginGameImport(path));$('gameChoices').append(button);}
        $('gameDialog').showModal();notice(job.message);return;
      }
      await new Promise(resolve=>setTimeout(resolve,750));
    }
  } finally {importing=false;$('importGame').disabled=false;}
}
async function beginGameImport(path) {
  if(importing)throw new Error('An import is already running.');
  const data=await api('import',{path});$('gameDialog').close();await followImport(data.jobId);
}
$('importGame').onclick=run(async()=>{const data=await api('bootstrap');$('recentGames').replaceChildren();$('gameChoices').replaceChildren();for(const item of data.recent){const button=document.createElement('button');button.textContent=item.name;button.onclick=run(()=>beginGameImport(item.source));$('recentGames').append(button);}$('gameDialog').showModal();await pickGamePath('file');});
async function pickGamePath(kind) {
  $('browseGame').disabled=true;$('browseFolder').disabled=true;
  try {
    const data=await api('pick-game',{kind});
    if(data.path)$('gamePath').value=data.path;
    $('gamePath').focus();
  } finally {$('browseGame').disabled=false;$('browseFolder').disabled=false;}
}
$('browseGame').onclick=run(()=>pickGamePath('file'));
$('browseFolder').onclick=run(()=>pickGamePath('folder'));
$('cancelGame').onclick=()=>$('gameDialog').close();
$('gameForm').onsubmit=run(async e=>{e.preventDefault();await beginGameImport($('gamePath').value.trim());});
if(hosted)run(async()=>{const data=await api('bootstrap');if(data.project)reset(validateProject(data.project));if(data.jobId)await followImport(data.jobId);})();
