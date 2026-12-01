/* Binary editing is layout-driven. No executable code from a pack is run. */
(function(root) {
'use strict';
const encoder = new TextEncoder(), decoder = new TextDecoder('utf-8', {fatal: true});
const MAX_BLOB = 8 * 1024 * 1024;
function requireThat(ok, message) { if (!ok) throw new Error(message); }
function crc32(bytes) {
  let crc = 0xffffffff;
  for (const b of bytes) { crc ^= b; for (let n = 0; n < 8; n++) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0); }
  return (crc ^ 0xffffffff) >>> 0;
}
function parseFmap(data, sectionOffset) {
  const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
  requireThat(data.length >= 4, 'Invalid FMAP section.');
  const count = view.getUint32(0, true), tableEnd = 4 + count * 20;
  requireThat(count >= 1 && count <= 512 && tableEnd <= data.length, 'Invalid FMAP run table.');
  const runs = [];
  let previousEnd = -1;
  for (let i = 0; i < count; i++) {
    const at = 4 + i * 20, fad = view.getUint32(at, true), sectors = view.getUint32(at + 4, true);
    const dataOffset = view.getUint32(at + 8, true), sourceCrc = view.getUint32(at + 12, true);
    const replacementCrc = view.getUint32(at + 16, true), size = sectors * 2048;
    requireThat(sectors > 0 && fad >= previousEnd && dataOffset >= tableEnd &&
      dataOffset <= data.length && size <= data.length - dataOffset, 'Invalid FMAP run.');
    if (sectionOffset !== undefined)
      requireThat((sectionOffset + dataOffset) % 512 === 0, 'FMAP replacement data is not 512-byte aligned.');
    const replacement = data.slice(dataOffset, dataOffset + size);
    requireThat(crc32(replacement) === replacementCrc, 'FMAP replacement CRC mismatch.');
    runs.push({fad, sectors, sourceCrc, replacement});
    previousEnd = fad + sectors;
  }
  return runs;
}
function rebuildFmap(data, sectionOffset) {
  const runs = parseFmap(data);
  const tableEnd = 4 + runs.length * 20;
  const dataStart = Math.ceil((sectionOffset + tableEnd) / 512) * 512 - sectionOffset;
  const size = dataStart + runs.reduce((n, run) => n + run.replacement.length, 0);
  const out = new Uint8Array(size), view = new DataView(out.buffer);
  view.setUint32(0, runs.length, true);
  let dataOffset = dataStart;
  runs.forEach((run, i) => {
    const at = 4 + i * 20;
    view.setUint32(at, run.fad, true); view.setUint32(at + 4, run.sectors, true);
    view.setUint32(at + 8, dataOffset, true); view.setUint32(at + 12, run.sourceCrc, true);
    view.setUint32(at + 16, crc32(run.replacement), true);
    out.set(run.replacement, dataOffset); dataOffset += run.replacement.length;
  });
  return out;
}
function parsePack(input) {
  const bytes = new Uint8Array(input), view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  requireThat(bytes.length >= 12 && decoder.decode(bytes.slice(0, 4)) === 'SRTR', 'Not an SRTR translation pack.');
  const count = view.getUint16(6, true), base = 12 + count * 12;
  const version = view.getUint16(4, true);
  requireThat((version === 1 || version === 2) && count <= 16 && base <= bytes.length && view.getUint32(8, true) === bytes.length, 'Invalid pack header.');
  const parts = [], ranges = [];
  for (let i = 0; i < count; i++) {
    const p = 12 + i * 12, tag = decoder.decode(bytes.slice(p, p + 4));
    const offset = view.getUint32(p + 4, true), size = view.getUint32(p + 8, true);
    requireThat(/^[\x20-\x7e]{4}$/.test(tag) && !parts.some(s => s.tag === tag) && size > 0 && offset >= base && offset + size <= bytes.length, 'Invalid pack section.');
    requireThat(!ranges.some(([a, b]) => offset < b && offset + size > a), 'Overlapping pack sections.');
    ranges.push([offset, offset + size]); parts.push({tag, data: bytes.slice(offset, offset + size)});
  }
  const byTag = tag => parts.find(p => p.tag === tag);
  requireThat(version !== 2 || !byTag('FILE'), 'Version 2 packs cannot contain FILE.');
  const fmap = byTag('FMAP');
  if (version === 2 && fmap) parseFmap(fmap.data, ranges[parts.indexOf(fmap)][0]);
  const get = tag => parts.find(p => p.tag === tag)?.data;
  requireThat(get('MTCH')?.length === 32 && get('ENTR')?.length === 24 && get('BLOB')?.length >= 8, 'Missing or invalid required sections.');
  const blob = get('BLOB'), bv = new DataView(blob.buffer);
  requireThat(bv.getUint32(0, true) === 0x02800000 && bv.getUint32(4, true) === blob.length - 8 && blob.length - 8 <= MAX_BLOB, 'Invalid BLOB layout.');
  return {version, parts, get};
}
function makePack(parts, version = 1) {
  requireThat((version === 1 || version === 2) && parts.length <= 16, 'Pack has no room for an editing section.');
  requireThat(version !== 2 || !parts.some(p => p.tag === 'FILE'), 'Version 2 packs cannot contain FILE.');
  requireThat(new Set(parts.map(p => p.tag)).size === parts.length, 'Duplicate pack section.');
  const base = 12 + parts.length * 12, encoded = [];
  let cursor = base;
  for (const part of parts) {
    const data = version === 2 && part.tag === 'FMAP' ? rebuildFmap(part.data, cursor) : part.data;
    encoded.push({tag: part.tag, data}); cursor += data.length;
  }
  const size = cursor;
  const out = new Uint8Array(size), view = new DataView(out.buffer);
  out.set(encoder.encode('SRTR')); view.setUint16(4, version, true); view.setUint16(6, encoded.length, true); view.setUint32(8, size, true);
  let offset = base;
  encoded.forEach((p, i) => { const at = 12 + i * 12; out.set(encoder.encode(p.tag), at); view.setUint32(at + 4, offset, true); view.setUint32(at + 8, p.data.length, true); out.set(p.data, offset); offset += p.data.length; });
  return out;
}
function profileFor(pack, supplied) {
  const profile = supplied || (pack.get('EDIT') ? JSON.parse(decoder.decode(pack.get('EDIT'))) : null);
  if (!profile) return null;
  if (supplied) requireThat(Number.isInteger(profile.blob_crc32) && profile.blob_crc32 === crc32(pack.get('BLOB')), 'This runtime profile does not match the imported pack.');
  requireThat(profile.version === 1 && ['roo-subtitles-v1', 'roo-subtitles-v2'].includes(profile.layout), 'Unsupported subtitle layout. The pack needs a compatible runtime profile.');
  const pointer = profile.pointer_offset, blob = pack.get('BLOB'), runtime = blob.slice(8), view = new DataView(runtime.buffer);
  requireThat(Number.isInteger(pointer) && pointer >= 0 && pointer % 4 === 0 && pointer + 4 <= runtime.length, 'Invalid subtitle pointer offset.');
  const bounded = profile.table_length_offset !== undefined || profile.blob_size_offset !== undefined;
  requireThat(!bounded || (Number.isInteger(profile.table_length_offset) && Number.isInteger(profile.blob_size_offset)), 'Subtitle bounds need both metadata offsets.');
  let tableLength = null;
  if (bounded) {
    const lengthOffset = profile.table_length_offset, sizeOffset = profile.blob_size_offset;
    const validSlot = offset => Number.isInteger(offset) && offset >= 0 && offset % 4 === 0 && offset + 4 <= runtime.length;
    requireThat(validSlot(lengthOffset) && validSlot(sizeOffset) && lengthOffset !== sizeOffset &&
      lengthOffset !== pointer && sizeOffset !== pointer, 'Invalid subtitle bounds metadata offsets.');
    requireThat(view.getUint32(sizeOffset, false) === runtime.length, 'BLOB size metadata does not match the runtime.');
    tableLength = view.getUint32(lengthOffset, false);
  }
  const table = view.getUint32(pointer) - 0x02800000;
  requireThat(table >= 0 && table + 4 <= runtime.length && table % 4 === 0, 'Subtitle pointer is outside the runtime.');
  const count = view.getUint32(table);
  const tableEnd = bounded ? table + tableLength : runtime.length;
  requireThat((!bounded || (tableLength >= 4 && tableEnd <= runtime.length)) &&
    table + 4 + count * 76 <= tableEnd && !(pointer >= table && pointer < (bounded ? tableEnd : table + 4 + count * 76)) &&
    (!bounded || ![profile.table_length_offset, profile.blob_size_offset].some(o => o >= table && o < tableEnd)), 'Invalid subtitle table.');
  // v2 appends a movie index after the rows: u32 count, then u32 cue and a 16-byte name per movie.
  const indexAt = table + 4 + count * 76;
  const movies = [];
  if (profile.layout === 'roo-subtitles-v2') {
    requireThat(indexAt + 4 <= tableEnd, 'Invalid movie index.');
    const n = view.getUint32(indexAt);
    requireThat(indexAt + 4 + n * 20 <= tableEnd && (!bounded || indexAt + 4 + n * 20 === tableEnd), 'Invalid movie index.');
    for (let i = 0; i < n; i++) {
      const at = indexAt + 4 + i * 20, raw = runtime.slice(at + 4, at + 20), nul = raw.indexOf(0);
      movies.push({cue: view.getUint32(at), name: decoder.decode(nul < 0 ? raw : raw.slice(0, nul))});
    }
  } else if (bounded) {
    requireThat(table + 4 + count * 76 === tableEnd, 'Subtitle table extent does not match its rows.');
  }
  if (profile.runtime_contract !== undefined) {
    const contract = profile.runtime_contract;
    requireThat(contract && contract.abi === 1 && contract.max_active_players === 1 &&
      contract.layout === profile.layout && contract.clock_hz === profile.clock_hz &&
      typeof contract.renderer === 'string' && contract.renderer.length > 0 &&
      Array.isArray(contract.movies) && contract.movies.length > 0 &&
      contract.movies.every(name => typeof name === 'string' && /^[A-Z0-9_.-]{1,15}$/.test(name)) &&
      new Set(contract.movies).size === contract.movies.length, 'Invalid subtitle adapter contract.');
    requireThat(movies.every(movie => contract.movies.includes(movie.name)),
      'This movie has no declared support in the game adapter.');
  }
  requireThat(Number.isFinite(profile.clock_hz) && profile.clock_hz > 0 && profile.clock_hz <= 1000, 'Invalid runtime clock rate.');
  return {...profile, table_offset: table, table_length: tableLength, count, movies};
}
// One record per movie that has subtitles, named by its file name as the runtime sees it.
function movieIndex(rows, tracks) {
  requireThat(Array.isArray(tracks), 'Movie subtitles need track metadata with movie names.');
  const cues = [...new Set(rows.map(r => r.cue))].sort((a, b) => a - b);
  const bytes = new Uint8Array(4 + cues.length * 20), view = new DataView(bytes.buffer);
  view.setUint32(0, cues.length);
  const normalizedNames = new Map();
  cues.forEach((cue, i) => {
    const track = tracks.find(t => t.cue === cue);
    requireThat(track && typeof track.mediaName === 'string', `Cue ${cue} has no movie name.`);
    const name = track.mediaName.replace(/\\/g, '/').split('/').pop().toUpperCase();
    const encodedName = encoder.encode(name);
    requireThat(name && encodedName.length <= 15 && /^[\x20-\x7e]+$/.test(name), `Movie name ${name} is invalid or longer than 15 bytes.`);
    requireThat(!normalizedNames.has(name), `Movie name collision after normalization: ${name}.`);
    normalizedNames.set(name, cue);
    view.setUint32(4 + i * 20, cue);
    bytes.set(encoder.encode(name), 8 + i * 20);
  });
  return bytes;
}
function validateRows(rows) {
  requireThat(Array.isArray(rows), 'Subtitle rows must be an array.');
  rows.forEach((r, i) => {
    const label = `Subtitle ${i + 1}`;
    requireThat(['cue', 'start', 'end'].every(k => Number.isInteger(r[k]) && r[k] >= 0 && r[k] <= 0xffffffff) && r.cue > 0 && r.end > r.start, `${label}: cue and timing must be valid unsigned frame counts.`);
    requireThat(typeof r.text === 'string' && /^[\x20-\x7e]*$/.test(r.text) && r.text.length <= 63 && r.text.split('|').length <= 2 && r.text.split('|').every(line => line.length <= 28), `${label}: use printable ASCII, at most two lines of 28 characters (| separates lines).`);
  });
  const ordered = rows.slice().sort((a, b) => a.cue - b.cue || a.start - b.start || a.end - b.end);
  for (let i = 1; i < ordered.length; i++) {
    const previous = ordered[i - 1], current = ordered[i];
    requireThat(previous.cue !== current.cue || previous.end <= current.start,
      'Subtitle rows for the same cue must not overlap.');
  }
}
function importPack(bytes, supplied) {
  const pack = parsePack(bytes), profile = profileFor(pack, supplied);
  if (!profile) return {pack, profile: null, rows: []};
  const runtime = pack.get('BLOB').slice(8), view = new DataView(runtime.buffer), rows = [];
  for (let i = 0; i < profile.count; i++) {
    const at = profile.table_offset + 4 + i * 76, raw = runtime.slice(at + 12, at + 76), nul = raw.indexOf(0);
    requireThat(nul >= 0, 'Subtitle text is not terminated.');
    const text = decoder.decode(raw.slice(0, nul)), meta = profile.rows?.[i] || {};
    rows.push({id: meta.id || `sub_${i + 1}`, original: meta.japanese || '', note: meta.note || '', cue: view.getUint32(at), start: view.getUint32(at + 4), end: view.getUint32(at + 8), text});
  }
  validateRows(rows);
  return {pack, profile, rows};
}
function exportPack(source, rows, supplied, tracks) {
  const {pack, profile, rows: originalRows} = importPack(source, supplied);
  requireThat(profile, 'This pack needs a matching runtime profile before it can be edited.');
  validateRows(rows);
  const cues = profile.cue_ids || [...new Set(originalRows.map(r => r.cue))];
  requireThat(rows.every(r => cues.includes(r.cue)), 'This runtime has no declared support for one of the cue IDs. Use a matching runtime support package.');
  const old = pack.get('BLOB'), oldLength = old.length - 8;
  // Append rather than moving existing tables, code, fonts, or unknown data.
  const trackList = tracks || profile.tracks;
  const index = profile.layout === 'roo-subtitles-v2' ? movieIndex(rows, trackList) : null;
  const tableAt = Math.ceil(oldLength / 4) * 4, length = tableAt + 4 + rows.length * 76 + (index ? index.length : 0);
  requireThat(length <= MAX_BLOB, 'Edited runtime exceeds the 8 MiB limit.');
  const blob = new Uint8Array(8 + length); blob.set(old);
  const view = new DataView(blob.buffer); view.setUint32(4, length, true);
  view.setUint32(8 + profile.pointer_offset, 0x02800000 + tableAt);
  if (profile.table_length_offset !== undefined) {
    const tableLength = length - tableAt;
    view.setUint32(8 + profile.table_length_offset, tableLength, false);
    view.setUint32(8 + profile.blob_size_offset, length, false);
  }
  view.setUint32(8 + tableAt, rows.length);
  rows.forEach((r, i) => { const at = 8 + tableAt + 4 + i * 76; view.setUint32(at, r.cue); view.setUint32(at + 4, r.start); view.setUint32(at + 8, r.end); blob.set(encoder.encode(r.text), at + 12); });
  if (index) blob.set(index, 8 + tableAt + 4 + rows.length * 76);
  const metadata = {...profile, rows: rows.map(r => ({id: r.id, japanese: r.original || '', note: r.note || ''}))};
  metadata.cue_ids = cues;
  delete metadata.blob_crc32;
  delete metadata.table_offset; delete metadata.table_length; delete metadata.count; delete metadata.movies;
  if (tracks) metadata.tracks = tracks;
  const parts = pack.parts.filter(p => p.tag !== 'EDIT').map(p => p.tag === 'BLOB' ? {tag: p.tag, data: blob} : p);
  parts.push({tag: 'EDIT', data: encoder.encode(JSON.stringify(metadata))});
  const result = makePack(parts, pack.version); importPack(result); return result;
}
const api = {parsePack, makePack, importPack, exportPack, validateRows, crc32};
if (typeof module !== 'undefined') module.exports = api; else root.EngPack = api;
})(globalThis);
