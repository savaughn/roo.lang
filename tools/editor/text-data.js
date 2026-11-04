/* Text authoring data is separate from timed subtitles and runtime pack data. */
'use strict';
const TextData = (() => {
  function validate(source) {
    if (!source || source.format !== 'roo-text' || source.version !== 1 ||
        !['id','name','identity'].every(k => typeof source[k] === 'string') ||
        !Array.isArray(source.glyphs) || source.glyphs.length > 10000 ||
        !source.glyphs.every(g => typeof g === 'string' && /^[a-f0-9]{256}$/.test(g)) ||
        !Array.isArray(source.rows) || source.rows.length > 100000 ||
        !Array.isArray(source.records) || source.records.length > 100000) throw new Error('Invalid roo-text dataset.');
    const records = new Set(), ids = new Set();
    for (const r of source.records) {
      const key = JSON.stringify([r.file,r.record]);
      if (typeof r.file !== 'string' || !Number.isSafeInteger(r.record) || r.record < 0 || typeof r.raw !== 'string' || !/^(?:[a-f0-9]{2})*$/.test(r.raw) || records.has(key)) throw new Error('Invalid text source record.');
      records.add(key);
    }
    for (const r of source.rows) {
      if (!['id','file','original','text','note','readingStatus'].every(k => typeof r[k] === 'string') || ids.has(r.id) ||
          !records.has(JSON.stringify([r.file,r.record])) || !Number.isSafeInteger(r.line) || r.line < 0 ||
          !Number.isSafeInteger(r.uncertain) || r.uncertain < 0 ||
          !Array.isArray(r.glyphs) || r.glyphs.length > 10000 || !r.glyphs.every(g => Number.isInteger(g) && g >= -1 && g < source.glyphs.length)) throw new Error('Invalid text translation row.');
      ids.add(r.id);
    }
    return source;
  }
  function merge(sources, incoming, options = {}) {
    const mode = options.mode || 'rediscover';
    if (!['rediscover','import-edits'].includes(mode)) throw new Error('Invalid text merge mode.');
    incoming.forEach(validate);
    const next = JSON.parse(JSON.stringify(sources));
    for (const source of incoming) {
      const index = next.findIndex(s => s.id === source.id), old = index < 0 ? null : next[index];
      const copy = JSON.parse(JSON.stringify(source));
      if (old) {
        const rows = new Map(old.rows.map(r => [r.id,r]));
        const oldRecords = new Map(old.records.map(r => [JSON.stringify([r.file,r.record]),r.raw]));
        const newRecords = new Map(copy.records.map(r => [JSON.stringify([r.file,r.record]),r.raw]));
        if (mode === 'import-edits' && JSON.stringify(old.glyphs) !== JSON.stringify(copy.glyphs)) {
          throw new Error('Source glyph table changed. Import edits only from the matching source dataset.');
        }
        if (mode === 'import-edits') {
          for (const [key, raw] of newRecords) {
            if (oldRecords.has(key) && oldRecords.get(key) !== raw) throw new Error('Source record changed. Import it as a separate dataset to preserve translations.');
          }
        }
        for (const r of copy.rows) {
          const previous = rows.get(r.id);
          if (previous) {
            const key = JSON.stringify([r.file,r.record]);
            if (!oldRecords.has(key) || oldRecords.get(key) !== newRecords.get(key)) throw new Error('Source record changed. Import it as a separate dataset to preserve translations.');
            if (mode === 'import-edits') {
              if (previous.file !== r.file || previous.record !== r.record || previous.line !== r.line ||
                  JSON.stringify(previous.glyphs) !== JSON.stringify(r.glyphs)) {
                throw new Error('Source glyph identity changed for a text row. Import edits only from the matching source dataset.');
              }
            } else {
              for (const key of ['original','text','note','readingStatus']) r[key] = previous[key];
            }
          }
        }
        if (mode === 'import-edits') {
          const incomingIds = new Set(copy.rows.map(r => r.id));
          for (const previous of old.rows) {
            if (!incomingIds.has(previous.id)) copy.rows.push(JSON.parse(JSON.stringify(previous)));
          }
          const incomingRecordKeys = new Set(copy.records.map(r => JSON.stringify([r.file,r.record])));
          for (const previous of old.records) {
            if (!incomingRecordKeys.has(JSON.stringify([previous.file,previous.record]))) copy.records.push(JSON.parse(JSON.stringify(previous)));
          }
        } else {
          const ids = new Set(copy.rows.map(r => r.id));
          if (old.rows.some(r => !ids.has(r.id))) throw new Error('Reimport would remove text rows. Keep the existing dataset or import under a new source ID.');
        }
        next[index] = copy;
      } else next.push(copy);
    }
    if (next.length > 100) throw new Error('Too many text sources.');
    return next;
  }
  function csv(sources) {
    // Prefix formula-like cells so spreadsheet applications treat source text as text.
    const cell = value => { let s = String(value); if (/^[=+@\-\t\r]/.test(s)) s = "'" + s; return '"' + s.replace(/"/g,'""') + '"'; };
    const rows = [['source','file','record','line','japanese','english','note','reading_status','uncertain_glyphs']];
    for (const s of sources) for (const r of s.rows) rows.push([s.id,r.file,r.record,r.line,r.original,r.text,r.note,r.readingStatus,r.uncertain]);
    return '\uFEFF' + rows.map(r => r.map(cell).join(',')).join('\r\n') + '\r\n';
  }
  return {validate, merge, csv};
})();
if (typeof module !== 'undefined') module.exports = TextData;
