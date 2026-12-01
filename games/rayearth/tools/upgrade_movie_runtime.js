#!/usr/bin/env node
'use strict';

const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const E = require(path.resolve(__dirname, '../../../tools/editor/pack.js'));

function fail(message) {
  throw new Error(message);
}

function equalBytes(a, b, message) {
  if (!a || !b || !Buffer.from(a).equals(Buffer.from(b))) fail(message);
}

function sectionOffset(bytes, tag) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const count = view.getUint16(6, true);
  for (let i = 0; i < count; i++) {
    const at = 12 + i * 12;
    if (Buffer.from(bytes.slice(at, at + 4)).toString('ascii') === tag) return view.getUint32(at + 4, true);
  }
  return -1;
}

function orderForExactFmap(parts, originalBytes) {
  const fmapIndex = parts.findIndex(part => part.tag === 'FMAP');
  if (fmapIndex < 0) return parts;
  const fmap = parts[fmapIndex];
  const others = parts.filter((_, index) => index !== fmapIndex);
  const base = 12 + parts.length * 12;
  const target = ((sectionOffset(originalBytes, 'FMAP') - base) % 512 + 512) % 512;
  const states = new Map([[0, []]]);
  for (let i = 0; i < others.length; i++) {
    const size = others[i].data.length;
    for (const [sum, indexes] of [...states]) {
      const next = (sum + size) % 512;
      if (!states.has(next)) states.set(next, [...indexes, i]);
    }
  }
  const beforeIndexes = states.get(target);
  if (!beforeIndexes) return null;
  const before = new Set(beforeIndexes);
  return [
    ...others.filter((_, index) => before.has(index)),
    fmap,
    ...others.filter((_, index) => !before.has(index)),
  ];
}

function main() {
  const [, , sourcePath, rebuiltPath, outputPath] = process.argv;
  if (!sourcePath || !rebuiltPath || !outputPath || process.argv.length !== 5) {
    fail('Usage: node games/rayearth/tools/upgrade_movie_runtime.js SOURCE.lang REBUILT_RUNTIME.lang OUTPUT.lang');
  }

  const sourceBytes = fs.readFileSync(sourcePath);
  const rebuiltBytes = fs.readFileSync(rebuiltPath);
  const source = E.importPack(sourceBytes);
  if (source.pack.get('RVWF')) {
    fail('Rebuild the proportional text renderer with the matching disc; RVWF code cannot be dropped');
  }
  const rebuilt = E.importPack(rebuiltBytes);
  if (source.profile?.layout !== 'roo-subtitles-v2' || rebuilt.profile?.layout !== 'roo-subtitles-v2') {
    fail('Both packs must use the roo-subtitles-v2 profile.');
  }

  equalBytes(source.pack.get('MTCH'), rebuilt.pack.get('MTCH'), 'MTCH identity differs between packs.');
  equalBytes(source.pack.get('ENTR'), rebuilt.pack.get('ENTR'), 'ENTR identity differs between packs.');

  const tracks = source.profile.movies.map(movie => ({cue: movie.cue, mediaName: movie.name}));
  // The rebuilt runtime's embedded edit metadata describes its existing caption
  // rows. Declare the source cues as supported for this export, since its movie
  // index/hooks are carried by the rebuilt runtime and the caller supplies the
  // source pack's movie mapping below.
  const runtimeParts = rebuilt.pack.parts.map(part => {
    if (part.tag !== 'EDIT') return {tag: part.tag, data: part.data};
    const metadata = JSON.parse(Buffer.from(part.data).toString('utf8'));
    metadata.cue_ids = [...new Set(source.rows.map(row => row.cue))];
    return {tag: part.tag, data: Buffer.from(JSON.stringify(metadata))};
  });
  const newBytes = E.makePack(runtimeParts, rebuilt.pack.version);
  const runtimePackBytes = E.exportPack(newBytes, source.rows, undefined, tracks);
  const runtimePack = E.importPack(runtimePackBytes);
  const replacements = new Map(runtimePack.pack.parts.map(part => [part.tag, part.data]));
  const replaceTags = new Set(['BLOB', 'PTCH', 'EDIT']);
  const parts = source.pack.parts.map(part => {
    if (!replaceTags.has(part.tag)) return {tag: part.tag, data: part.data};
    const replacement = replacements.get(part.tag);
    if (!replacement) fail(`Rebuilt runtime is missing required ${part.tag} section.`);
    return {tag: part.tag, data: replacement};
  });
  for (const tag of replaceTags) {
    if (!source.pack.get(tag)) fail(`Source pack is missing required ${tag} section.`);
  }

  let orderedParts = orderForExactFmap(parts, sourceBytes);
  if (!orderedParts && source.pack.get('FMAP')) {
    // EDIT is regenerated metadata, so harmless trailing JSON whitespace can
    // place the v2 FMAP at the same 512-byte alignment as in the source pack.
    const edit = parts.find(part => part.tag === 'EDIT');
    if (!edit) fail('Cannot preserve FMAP bytes without an EDIT section.');
    for (let padding = 1; padding <= 512 && !orderedParts; padding++) {
      const candidate = parts.map(part => part.tag === 'EDIT'
        ? {tag: part.tag, data: Buffer.concat([part.data, Buffer.alloc(padding, 0x20)])}
        : part);
      orderedParts = orderForExactFmap(candidate, sourceBytes);
    }
    if (!orderedParts) fail('Cannot preserve FMAP bytes with a valid section ordering.');
  }
  const assembled = E.makePack(orderedParts, source.pack.version);
  const verified = E.importPack(assembled);
  assert.deepStrictEqual(verified.rows, source.rows, 'Subtitle rows changed during runtime assembly.');
  equalBytes(verified.pack.get('MTCH'), source.pack.get('MTCH'), 'Assembled MTCH changed.');
  equalBytes(verified.pack.get('ENTR'), source.pack.get('ENTR'), 'Assembled ENTR changed.');
  for (const part of source.pack.parts) {
    if (!replaceTags.has(part.tag)) {
      equalBytes(verified.pack.get(part.tag), part.data, `Preserved section ${part.tag} changed.`);
    }
  }

  // Exclusive creation ensures an existing output can never be overwritten.
  fs.writeFileSync(outputPath, assembled, {flag: 'wx'});
  const hash = crypto.createHash('sha256').update(assembled).digest('hex');
  const preserved = source.pack.parts.filter(part => !replaceTags.has(part.tag)).map(part => part.tag);
  console.log(`SHA256 ${hash}`);
  console.log(`Movies ${source.profile.movies.length}`);
  console.log(`Subtitle rows ${source.rows.length}`);
  console.log(`Preserved section tags ${preserved.join(', ')}`);
}

try {
  main();
} catch (error) {
  console.error(`upgrade_movie_runtime: ${error.message}`);
  process.exitCode = 1;
}
