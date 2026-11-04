/* Tests for game-text source validation, reimport merging, and CSV export. */
'use strict';
const assert = require('node:assert/strict');
const TextData = require('../tools/editor/text-data.js');

const glyph = n => n.toString(16).padStart(2, '0').repeat(128);
function source(id, file, record, raw, rowId, original = '日本語') {
  return {
    format: 'roo-text', version: 1, id, name: `Dataset ${id}`, identity: 'GS-9018 V1.007',
    glyphs: [glyph(1)],
    records: [{file, record, raw}],
    rows: [{id: rowId, file, record, line: 0, glyphs: [0], original, text: '', note: '',
      uncertain: 0, readingStatus: 'ocr-draft'}],
  };
}
const clone = value => JSON.parse(JSON.stringify(value));

function testMergePreservesEditsAndAcceptsMultipleDatasets() {
  const old = source('disc-a', 'MSG.BIN', 0, '2122', 'line-a');
  Object.assign(old.rows[0], {original: '手修正', text: 'English', note: 'check scene', readingStatus: 'edited'});
  const incoming = source('disc-a', 'MSG.BIN', 0, '2122', 'line-a', 'OCR draft');
  const second = source('disc-b', 'OTHER.BIN', 2, '30', 'line-b');
  const merged = TextData.merge([old], [incoming, second]);
  assert.equal(merged.length, 2);
  assert.deepEqual(merged[0].rows[0], old.rows[0]);
  assert.equal(merged[0].rows[0].original, '手修正');
  assert.equal(merged[0].rows[0].text, 'English');
  assert.equal(merged[0].rows[0].note, 'check scene');
  assert.equal(merged[0].rows[0].readingStatus, 'edited');
  assert.equal(merged[1].id, 'disc-b');
  assert.equal(merged[1].rows[0].original, '日本語');
}

function testChangedRawAndMissingRowsFailWithoutMutation() {
  const old = source('disc-a', 'MSG.BIN', 0, '2122', 'line-a');
  Object.assign(old.rows[0], {text: 'Saved translation', note: 'saved note'});
  const before = JSON.stringify([old]);
  const changed = source('disc-a', 'MSG.BIN', 0, '2123', 'line-a');
  assert.throws(() => TextData.merge([old], [changed]), /Source record changed/);
  assert.equal(JSON.stringify([old]), before);

  const two = clone(old);
  const extraRecord = {file: 'MSG.BIN', record: 1, raw: '2223'};
  two.records.push(extraRecord);
  two.rows.push({id: 'line-b', file: 'MSG.BIN', record: 1, line: 0, glyphs: [0], original: '追加',
    text: 'Keep this too', note: 'note', uncertain: 0, readingStatus: 'edited'});
  const incomingMissing = source('disc-a', 'MSG.BIN', 0, '2122', 'line-a');
  const snapshot = JSON.stringify([two]);
  assert.throws(() => TextData.merge([two], [incomingMissing]), /remove text rows/);
  assert.equal(JSON.stringify([two]), snapshot);
  assert.equal(two.rows[1].text, 'Keep this too');
}

function testImportEditsAppliesAuthoredFieldsAndPreservesOtherRowsAndDatasets() {
  const current = source('disc-a', 'MSG.BIN', 0, '2122', 'line-a');
  Object.assign(current.rows[0], {original: 'OCR', text: '', note: '', readingStatus: 'ocr-draft'});
  const untouched = source('disc-a', 'MSG.BIN', 1, '2324', 'line-b', '別の行');
  untouched.rows[0].text = 'Keep existing';
  current.records.push(...untouched.records);
  current.rows.push(...untouched.rows);
  const other = source('disc-b', 'OTHER.BIN', 2, '30', 'line-c');
  const exported = source('disc-a', 'MSG.BIN', 0, '2122', 'line-a', 'Corrected Japanese');
  Object.assign(exported.rows[0], {text: 'English translation', note: 'translator note', readingStatus: 'edited'});
  const merged = TextData.merge([current, other], [exported], {mode: 'import-edits'});
  assert.equal(merged.length, 2);
  assert.equal(merged[0].rows.length, 2);
  assert.equal(merged[0].rows[0].original, 'Corrected Japanese');
  assert.equal(merged[0].rows[0].text, 'English translation');
  assert.equal(merged[0].rows[0].note, 'translator note');
  assert.equal(merged[0].rows[0].readingStatus, 'edited');
  assert.deepEqual(merged[0].rows[1], untouched.rows[0]);
  assert.deepEqual(merged[1], other);
}

function testImportEditsRejectsChangedRawAndGlyphIdentity() {
  const current = source('disc-a', 'MSG.BIN', 0, '2122', 'line-a');
  const changedRaw = source('disc-a', 'MSG.BIN', 0, '2123', 'line-a');
  assert.throws(() => TextData.merge([current], [changedRaw], {mode: 'import-edits'}), /Source record changed/);

  const changedGlyphTable = source('disc-a', 'MSG.BIN', 0, '2122', 'line-a');
  changedGlyphTable.glyphs[0] = glyph(2);
  assert.throws(() => TextData.merge([current], [changedGlyphTable], {mode: 'import-edits'}), /glyph table changed/);

  const changedRowGlyph = source('disc-a', 'MSG.BIN', 0, '2122', 'line-a');
  changedRowGlyph.rows[0].glyphs = [-1];
  assert.throws(() => TextData.merge([current], [changedRowGlyph], {mode: 'import-edits'}), /glyph identity changed/);
}

function testValidationRejectsBadGlyphIndicesAndDuplicateIdsOrRecords() {
  const badGlyph = source('disc-a', 'MSG.BIN', 0, '21', 'line-a');
  badGlyph.rows[0].glyphs = [1];
  assert.throws(() => TextData.validate(badGlyph), /Invalid text translation row/);

  const duplicateIds = source('disc-a', 'MSG.BIN', 0, '21', 'line-a');
  duplicateIds.rows.push({...clone(duplicateIds.rows[0])});
  assert.throws(() => TextData.validate(duplicateIds), /Invalid text translation row/);

  const duplicateRecords = source('disc-a', 'MSG.BIN', 0, '21', 'line-a');
  duplicateRecords.records.push({...clone(duplicateRecords.records[0])});
  assert.throws(() => TextData.validate(duplicateRecords), /Invalid text source record/);
}

function testCsvEscapesUnicodeQuotesAndMultilineAndPrefixesFormulas() {
  const data = source('disc-a', 'MESSAGES/日本語.BIN', 7, '21', 'line-a', '=SUM(1,2)\n日本語 "台詞"');
  data.rows[0].text = 'first line\nsecond, "quoted" line';
  data.rows[0].note = '+cmd\r\n@next';
  const csv = TextData.csv([data]);
  assert.ok(csv.startsWith('\uFEFF'));
  assert.ok(csv.endsWith('\r\n'));
  assert.ok(csv.includes('"\'=SUM(1,2)\n日本語 ""台詞"""'));
  assert.ok(csv.includes('"first line\nsecond, ""quoted"" line"'));
  assert.ok(csv.includes('"\'+cmd\r\n@next"'));
  assert.ok(csv.includes('"MESSAGES/日本語.BIN"'));
  const header = '"source","file","record","line","japanese","english","note","reading_status","uncertain_glyphs"';
  assert.ok(csv.slice(1).startsWith(header + '\r\n'));
  assert.equal((csv.match(/\r\n/g) || []).length, 3); // Header, embedded quoted note newline, final row terminator.
}

for (const test of [testMergePreservesEditsAndAcceptsMultipleDatasets,
  testChangedRawAndMissingRowsFailWithoutMutation,
  testImportEditsAppliesAuthoredFieldsAndPreservesOtherRowsAndDatasets,
  testImportEditsRejectsChangedRawAndGlyphIdentity,
  testValidationRejectsBadGlyphIndicesAndDuplicateIdsOrRecords,
  testCsvEscapesUnicodeQuotesAndMultilineAndPrefixesFormulas]) {
  test();
  console.log(`PASS ${test.name}`);
}
