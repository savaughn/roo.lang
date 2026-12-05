#!/usr/bin/env python3
"""Build an SD-image pack for counted Black/Matrix scenario messages."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
from executable_sdk import LIMIT, fingerprint
from saturn_disc import Disc
sys.path.insert(0, str(HERE / 'graphics'))
import graphics_replace  # noqa: E402


def read_member(archive, index):
    if archive[:4] != b'CMP ' or len(archive) < 2048:
        raise ValueError('Expected a CMP sector archive')
    count = struct.unpack_from('>H', archive, 8)[0]
    # The member table may span several sectors (CHAR.DAT: 692 members, header sectors at +10).
    header = max(1, struct.unpack_from('>H', archive, 10)[0]) * 2048
    if not 0 <= index < count or 16 + 4 * count > header or header > len(archive):
        raise ValueError(f'Invalid member index {index}')
    sector, sectors = struct.unpack_from('>HH', archive, 16 + 4 * index)
    start, end = sector * 2048, (sector + sectors) * 2048
    if start < header or end <= start or end > len(archive):
        raise ValueError(f'Invalid member extent {index}')
    return start, end


def row_label(row):
    member = row.get('member')
    offset = row.get('offset')
    where = f'member {member} ' if member is not None else ''
    return f'{where}offset {offset:#x}' if isinstance(offset, int) else f'{where}row'


def guarded(row, action, tiles, failures):
    """Run action(row). With a `failures` list a failing row is recorded and skipped instead of raising.

    action validates before it writes, so a failed row leaves no bytes behind; tiles it added to the shared
    tile table are taken back (the table is insertion ordered and assigns tokens by length).
    """
    mark = len(tiles) if tiles is not None else 0
    try:
        action(row)
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        if failures is None:
            raise
        while tiles is not None and len(tiles) > mark:
            tiles.popitem()
        failures.append(dict(member=row.get('member'), offset=row.get('offset'), source=row.get('_source'),
                             row=row_label(row), error=str(exc) if not isinstance(exc, KeyError) else f'missing key {exc}'))


def encode_cells(text, width, glyphs, pair_glyphs, paired_tokens, label):
    capacity = width * (2 if pair_glyphs else 1)
    if not isinstance(text, str) or len(text) > capacity:
        raise ValueError(f'{label}: expected at most {capacity} characters in {width} native cells')
    if not pair_glyphs:
        try:
            return [glyphs[character] for character in text.ljust(width)]
        except KeyError as exc:
            raise ValueError(f'{label}: unmapped glyph {exc.args[0]!r}') from exc
    if paired_tokens is None:
        raise ValueError(f'{label}: paired glyphs require a runtime font table')
    if any(not 0x20 <= ord(character) <= 0x7e for character in text):
        raise ValueError(f'{label}: paired glyphs require printable ASCII')
    tokens = []
    for position in range(0, len(text), 2):
        pair = text[position:position + 2].ljust(2)
        if pair not in paired_tokens:
            token = 0x0800 + len(paired_tokens)
            if token >= 0xf000:
                raise ValueError('Paired glyph table overlaps native controls')
            paired_tokens[pair] = token
        tokens.append(paired_tokens[pair])
    return tokens + [glyphs[' ']] * (width - len(tokens))


def uses_paired_glyphs(row, label):
    paired = row.get('pair_glyphs', False)
    if type(paired) is not bool:
        raise ValueError(f'{label}: pair_glyphs must be a boolean')
    return paired


LAYOUTS = ('native', 'paired', 'proportional')
FIRST_TILE_TOKEN = 0x0800
# Native column stride of the message sprite builder (0x0604ef5a: x = column * 13, glyph sprites are
# 16 px wide, so a tile owns 13 px; research/tile-renderer-findings.json). A cell of proportional
# text is 13 px, a 16 column line 208 px. Paired tiles (8 px letters on a 16 px grid) are deprecated.
TILE_ADVANCE = 13
# A final '.', '?' or '!' of proportional text is the native punctuation glyph (latin-glyphs.json
# 0x13/0x14/0x15; ink columns 3..10 of its sprite, clear of the previous tile's blank columns 13..15).
# Tokens 0x10..0x1f may stand in the 17th column of the window, so such a line holds 17 tokens.
NATIVE_PUNCTUATION = '.?!'
TILE_BYTES = 96
NAME_FIELD_CELLS = 8
BLOB_RESERVE = 0x10000  # code, SDK startup and helpers
_METRICS = {}


# Tighter spacings for a line that needs a 17th cell at the normal spacing (tried in order, before the native
# punctuation token): 3 px spaces, then also no forced blank column between inked letters. Only a line that
# does not fit 16 cells otherwise is drawn with them; see proportional_plan.
TIGHT_SPACINGS = (dict(letter_gap=1, space_width=3), dict(letter_gap=0, space_width=3))


def proportional_font(spacing=None):
    """The shared proportional renderer (imports PIL only when the layout is used); `spacing` picks a TIGHT_SPACINGS entry."""
    key = ('font', spacing)
    if key not in _METRICS:
        sys.path.insert(0, str(HERE.parent / 'research'))
        from paired_tiles import ProportionalFont
        _METRICS[key] = ProportionalFont(**({} if spacing is None else TIGHT_SPACINGS[spacing]))
    return _METRICS[key]


def row_layout(row, label, default='rows'):
    """Row layout: its own "text_layout" ("layout" is prose in existing rows), else the builder default, else pair_glyphs."""
    paired = uses_paired_glyphs(row, label)
    layout = row.get('text_layout')
    if layout is None:
        if default == 'proportional':
            return 'proportional'
        return 'paired' if paired else 'native'
    if layout not in LAYOUTS:
        raise ValueError(f'{label}: text_layout must be one of {", ".join(LAYOUTS)}')
    return layout


def tile_token(tile, glyphs, tile_tokens, label):
    """Token for one proportional tile: blank tiles use the native blank, others dedupe by bitmap."""
    if not any(tile):
        return glyphs[' ']
    token = tile_tokens.get(tile)
    if token is None:
        token = FIRST_TILE_TOKEN + len(tile_tokens)
        if token >= 0xf000:
            raise ValueError(f'{label}: tile table overlaps native controls '
                             f'(more than {0xf000 - FIRST_TILE_TOKEN} unique tiles)')
        tile_tokens[tile] = token
    return token


def encode_proportional(text, width, glyphs, tile_tokens, label):
    if tile_tokens is None:
        raise ValueError(f'{label}: proportional glyphs require a runtime font table')
    if not isinstance(text, str):
        raise ValueError(f'{label}: expected text')
    font = proportional_font()
    needed = font.width(text)
    if needed > width * TILE_ADVANCE:
        raise ValueError(f'{label}: needs {needed} px but {width} native cells hold {width * TILE_ADVANCE} px')
    return [tile_token(tile, glyphs, tile_tokens, label) for tile in font.tiles(text, width)]


def encode_line(text, width, glyphs, layout, tile_tokens, label):
    if layout == 'proportional':
        return encode_proportional(text, width, glyphs, tile_tokens, label)
    return encode_cells(text, width, glyphs, layout == 'paired', tile_tokens, label)


# Native message window geometry, measured from the T-20115G V1.001 typewriter consumer
# 0x0604d174 (window 0, the scenario dialogue window; constants stored by 0x0604d05e/0x0604d06a)
# and confirmed with scratch records in record_harness.py. Wrapping is by token COLUMN, not by
# pixel advance: every token (blank 0x0020 and 0x08xx tiles included) advances one 13 px column.
# Before drawing a text token in column c the consumer wraps to the next row (a blank line is
# left if an F000 follows) unless
#   c <= 14, or c == 15 and token >= 0x10, or c == 16 and 0x10 <= token <= 0x1f.
# So ordinary tokens (letters, tiles, blanks) may only occupy columns 0..15; column 16 (the
# 17th cell) is reserved for the punctuation glyphs 0x10..0x1f (e.g. 0x0010) and a 17th blank
# wraps. See README "Message window width".
WINDOW_COLUMNS = 17
WINDOW_ROWS = 3
TEXT_CELLS = WINDOW_COLUMNS - 1
# Lines of 19+ native cells never occur in the dialogue window (the longest are 18). The ones in the
# data are opcode 32 choice-list records (20..70 cells) drawn by a different consumer (0x0604e398,
# geometry from the opcode's own parameter block), whose wrap behaviour is NOT measured here. They
# keep the previous rule: text padded in place to the native width, no 17-column constraint.
WIDE_LINE = WINDOW_COLUMNS + 2
# Largest record accepted: native dialogue records reach 68 tokens (menus 70). The bulk glyph
# builder (0x0604f38c) uploads 96 bytes per glyph token to VDP1 from 0x25c0a000 in batches of 64,
# so the count is not limited to 64. Harness: 200-token scratch records rendered with all
# glyph textures correct; 210 or more corrupted the message cursor. 128 keeps a wide margin.
MAX_RECORD_TOKENS = 128

# Inline dynamic tokens. A text line may carry native controls: 0xF1xx dynamic-string references and
# 0xF2xx appearance values. Measured on the T-20115G V1.001 typewriter consumer 0x0604d174 and the
# glyph builder 0x0604f38c:
#   * 0xF1xx: the consumer (0x0604d234..0x0604d256) looks up the string pointer in the 8-entry table at
#     0x0608c048 (index = low byte), stores the string's first BE16 (its COUNT) at 0x0608c474 and sets
#     the dynamic flag 0x0608c464. The reference token itself draws nothing; each following step draws
#     one cell from the string until COUNT cells are done, so a reference expands to COUNT ordinary
#     columns, one 13 px cell per glyph token. The builder 0x0604f38c expands the same string
#     (0x0604f3ec..0x0604f424) when it makes the textures. The table is filled by 0x0604c820..0x0604c83c
#     with *(0x0607b520) + 0x100 + 20 * index, a 20-byte slot: COUNT plus at most 9 glyph tokens.
#   * 0xF2xx: stores the low three bits at 0x0608c0ce (appearance); draws nothing, zero columns.
# The runtime name length is 1..8 for the player name buffer (task statement; the slot itself would
# hold 9), so the builder reserves DYNAMIC_NAME_COLUMNS for every 0xF1xx reference ("dynamic_columns"
# in a row overrides it, at most DYNAMIC_SLOT_COLUMNS). English placeholders are {f101}, {name} (any
# 0xF1xx), {style} (any 0xF2xx), {ctrl} (either) and exact {f200}-style forms.
DYNAMIC_NAME_COLUMNS = 8
DYNAMIC_SLOT_COLUMNS = 9
PLACEHOLDER = re.compile(r'\{(name|style|ctrl|f[12][0-9a-f]{2})\}', re.IGNORECASE)
CONTROL_RANGE = (0xF100, 0xF2FF)


def native_column_ok(column, token):
    """True when the native consumer draws `token` in `column` without wrapping first."""
    if column <= WINDOW_COLUMNS - 3:
        return True
    if column == WINDOW_COLUMNS - 2:
        return token >= 0x10
    if column == WINDOW_COLUMNS - 1:
        return 0x10 <= token <= 0x1f
    return False


def layout_violation(tokens, cost=None):
    """(column, token) of the first token of one text line that the native window would wrap.

    `cost` maps a token to the columns it occupies (see DynamicColumns); without it every token is
    one column. A dynamic name reference expands to its runtime glyphs, each drawn as an ordinary
    token (assumed >= 0x10), so every column it covers must be 0..15.
    """
    column = 0
    for token in tokens:
        width = 1 if cost is None else cost(token)
        if cost is not None and token >= 0xF100:
            if width and not native_column_ok(column + width - 1, 0x20):
                return column + width - 1, token
            column += width
            continue
        if not native_column_ok(column, token):
            return column, token
        column += 1
    return None


def usable_cells(width):
    """Cells of ordinary text a line of `width` original cells can carry (the 17th is reserved)."""
    return width if width >= WIDE_LINE else min(width, TEXT_CELLS)


def line_cells(width):
    """Cells a wrapped window line may hold: 16 ordinary columns; a wide (menu) line keeps its native width."""
    return width if width >= WIDE_LINE else TEXT_CELLS


def reachable_cells(width):
    """Cells a line may fill at most: the 17th only works for a punctuation token (checked later)."""
    return width if width >= WIDE_LINE else min(width, WINDOW_COLUMNS)


def split_punctuation(text, layout):
    """(body, final) of a proportional line whose last character could become a native punctuation token.

    A text ending in an ellipsis (two or more dots) is not split: ".. ." would detach the third dot. Only the
    last-resort pass (_NATIVE['ellipsis']) splits one, when the line cannot be placed any other way.
    """
    if (layout == 'proportional' and len(text) > 0 and text[-1] in NATIVE_PUNCTUATION
            and (text[-2:] != '..' or _NATIVE['ellipsis'])):
        return text[:-1], text[-1]
    return text, None


# Layout levels of one row; replace_messages.edit tries them in order and keeps the first that places the row:
#   LEVEL_TILES   every line in tiles at the normal spacing (wrapping moves a word down instead of using column 17);
#   LEVEL_TIGHT   a line that needs more than 16 cells may use a TIGHT_SPACINGS spacing;
#   LEVEL_NATIVE  then a final single . ? ! may become the native punctuation token in the 17th column;
#   prefer        every line that ends in . ? ! uses the native token, so padding can go in front of it;
#   ellipsis      as prefer, and an ellipsis may give up its last dot (last resort).
# Outside replace_messages (direct calls) the level is LEVEL_NATIVE.
LEVEL_TILES, LEVEL_TIGHT, LEVEL_NATIVE = 0, 1, 2
LAYOUT_PASSES = ((LEVEL_TILES, False, False), (LEVEL_TIGHT, False, False), (LEVEL_NATIVE, False, False),
                 (LEVEL_NATIVE, True, False), (LEVEL_NATIVE, True, True))
_NATIVE = {'prefer': False, 'ellipsis': False, 'level': LEVEL_NATIVE}
# Lines encoded with a tight spacing / a native punctuation token in the current replace_messages pass.
_USED = {'tight': 0, 'native': 0}


def _text_cells(font, text, keep_trailing):
    return -(-(segment_px(font, text) if keep_trailing else font.width(text)) // TILE_ADVANCE)


def proportional_plan(text, keep_trailing, limit=TEXT_CELLS):
    """(tiled_text, final, cells, font) for a proportional text.

    The whole text is tiles (punctuation included, so "word!" has no gap and "..." stays whole) unless
    it needs more than `limit` ordinary cells. Then (by layout level, see LAYOUT_PASSES) it is drawn with a
    tighter spacing that fits `limit`, or else, if it ends in a single . ? !, that character becomes the
    native punctuation token, which may stand in the 17th column. `limit` None never does either.
    keep_trailing counts trailing spaces (a segment followed by a control); a whole line drops them.
    """
    text = text if keep_trailing else text.rstrip(' ')
    font = proportional_font()
    tiles = _text_cells(font, text, keep_trailing)
    if limit is None:
        return text, None, tiles, font
    body, final = split_punctuation(text, 'proportional')
    if final is not None and _NATIVE['prefer']:
        return body, final, _text_cells(font, body, True) + 1, font
    if tiles <= limit:
        return text, None, tiles, font
    if _NATIVE['level'] >= LEVEL_TIGHT:
        for spacing in range(len(TIGHT_SPACINGS)):
            tight = proportional_font(spacing)
            cells = _text_cells(tight, text, keep_trailing)
            if cells <= limit:
                return text, None, cells, tight
    if final is not None and _NATIVE['level'] >= LEVEL_NATIVE:
        return body, final, _text_cells(font, body, True) + 1, font
    return text, None, tiles, font


def proportional_cells(text, keep_trailing, limit=TEXT_CELLS):
    """Cells of proportional text: its tile run, or the tiles of its body plus one native punctuation token."""
    return proportional_plan(text, keep_trailing, limit)[2]


def proportional_tokens(text, cells, glyphs, tile_tokens, label, keep_trailing, limit=TEXT_CELLS):
    """Tokens of a proportional text: tiles, then the native punctuation token if the plan needs one."""
    if tile_tokens is None:
        raise ValueError(f'{label}: proportional glyphs require a runtime font table')
    if not isinstance(text, str):
        raise ValueError(f'{label}: expected text')
    body, final, needed, font = proportional_plan(text, keep_trailing, limit)
    if needed > cells:
        raise ValueError(f'{label}: needs {needed} cells ({needed * TILE_ADVANCE} px of {TILE_ADVANCE} px cells) '
                         f'but only {cells} are available')
    used = needed - (final is not None)
    _USED['tight'] += font is not proportional_font()
    _USED['native'] += final is not None
    tokens = [tile_token(tile, glyphs, tile_tokens, label) for tile in font.tiles(body, used)] if used else []
    if final is not None:
        if final not in glyphs:
            raise ValueError(f'{label}: unmapped glyph {final!r}')
        tokens.append(glyphs[final])
    return tokens


def encode_content(text, cells, glyphs, layout, tile_tokens, label):
    """Tokens for one line's text without trailing padding; at most `cells` of them."""
    if layout == 'proportional':
        # A window line (17 cells) holds 16 ordinary cells; its 17th column takes only native punctuation.
        return proportional_tokens(text, cells, glyphs, tile_tokens, label, False,
                                   cells - 1 if cells == WINDOW_COLUMNS else cells)
    paired = layout == 'paired'
    capacity = cells * (2 if paired else 1)
    if not isinstance(text, str) or len(text) > capacity:
        raise ValueError(f'{label}: expected at most {capacity} characters in {cells} native cells')
    if not paired:
        try:
            return [glyphs[character] for character in text]
        except KeyError as exc:
            raise ValueError(f'{label}: unmapped glyph {exc.args[0]!r}') from exc
    if tile_tokens is None:
        raise ValueError(f'{label}: paired glyphs require a runtime font table')
    if any(not 0x20 <= ord(character) <= 0x7e for character in text):
        raise ValueError(f'{label}: paired glyphs require printable ASCII')
    tokens = []
    for position in range(0, len(text), 2):
        pair = text[position:position + 2].ljust(2)
        if pair not in tile_tokens:
            token = FIRST_TILE_TOKEN + len(tile_tokens)
            if token >= 0xf000:
                raise ValueError('Paired glyph table overlaps native controls')
            tile_tokens[pair] = token
        tokens.append(tile_tokens[pair])
    return tokens


class DynamicColumns:
    """Columns each native control occupies at runtime: 0xF1xx the reserved name width, 0xF2xx none."""

    def __init__(self, default=DYNAMIC_NAME_COLUMNS, table=None):
        self.default = default
        self.table = dict(table or {})
        self.worst = max([default, *self.table.values()])

    def __call__(self, token):
        if token < 0xF100:
            return 1
        if token < 0xF200:
            return self.table.get(f'f{token & 0xfff:03x}', self.default)
        return 0

    def placeholder(self, name):
        """Columns a placeholder reserves; unspecific ones ({name}, {ctrl}) take the worst case."""
        key = name.lower()
        if key == 'style' or key.startswith('f2'):
            return 0
        if key.startswith('f1'):
            return self(0xF000 | int(key[1:], 16))
        return self.worst


def dynamic_columns(row, label):
    spec = row.get('dynamic_columns', DYNAMIC_NAME_COLUMNS)
    table = {}
    if isinstance(spec, dict):
        table = {str(key).lower(): value for key, value in spec.items() if key != 'default'}
        spec = spec.get('default', DYNAMIC_NAME_COLUMNS)
    for value in (spec, *table.values()):
        if type(value) is not int or not 1 <= value <= DYNAMIC_SLOT_COLUMNS:
            raise ValueError(f'{label}: dynamic_columns must be 1..{DYNAMIC_SLOT_COLUMNS} columns '
                             f'(a runtime string slot holds 9 glyph tokens)')
    if any(not re.fullmatch(r'f1[0-9a-f]{2}', key) for key in table):
        raise ValueError(f'{label}: dynamic_columns keys must look like "f101" or "default"')
    return DynamicColumns(spec, table)


def line_controls(original_line, label, index):
    """The native controls of one Japanese line, in order; only 0xF1xx/0xF2xx are supported inline."""
    controls = [token for token in original_line if token >= 2048]
    if any(not CONTROL_RANGE[0] <= token <= CONTROL_RANGE[1] for token in controls):
        raise ValueError(f'{label} line {index + 1}: only F1xx and F2xx controls can sit inside a text line')
    return controls


def has_placeholders(text):
    return isinstance(text, str) and PLACEHOLDER.search(text) is not None


def row_uses_placeholders(row):
    values = [row.get('speaker')]
    for key in ('english', 'english_lines'):
        value = row.get(key)
        values.extend(value if isinstance(value, list) else [value])
    return any(has_placeholders(value) for value in values)


def columns_of(tokens, cost):
    return sum(cost(token) for token in tokens) if cost else len(tokens)


def space_advance(font):
    return font._glyph(' ')[0]


def segment_px(font, text):
    """Pixels a text run needs from its left edge to the end of its last character, spaces included."""
    return font.width(text) + (len(text) - len(text.rstrip(' '))) * space_advance(font)


def segment_cells(text, layout, limit=None):
    """Native cells (tokens) one text segment occupies; a segment is its own tile run or pair run.

    `limit` (proportional): ordinary cells left for a segment that ends its line; only such a segment may
    end in the native punctuation token. None: always tiles."""
    if not text:
        return 0
    if layout == 'proportional':
        return proportional_cells(text, True, limit)
    return -(-len(text) // 2) if layout == 'paired' else len(text)


def encode_segment(text, glyphs, layout, tile_tokens, label, limit=None):
    cells = segment_cells(text, layout, limit)
    if not cells:
        return []
    if layout == 'proportional':
        return proportional_tokens(text, cells, glyphs, tile_tokens, label, True, limit)
    return encode_content(text, cells, glyphs, layout, tile_tokens, label)


def check_placeholder(name, token, label):
    key = name.lower()
    if key == 'name':
        ok = token >> 8 == 0xF1
    elif key == 'style':
        ok = token >> 8 == 0xF2
    elif key == 'ctrl':
        ok = True
    else:
        ok = token == 0xF000 | int(key[1:], 16)
    if not ok:
        raise ValueError(f'{label}: placeholder {{{name}}} stands where the Japanese line has control {token:#06x}')


def encode_control_line(text, controls, cost, width, glyphs, layout, tile_tokens, label):
    """Tokens of one English line whose {placeholders} stand for the given native controls, in order.

    Each text segment between placeholders is encoded on its own (proportional tile run or pairs). The
    controls keep their exact tokens. Fit is checked in COLUMNS: a 0xF1xx reference reserves its runtime
    name width, so the line (name glyphs included) must stay within the 17-column window.
    """
    parts = PLACEHOLDER.split(text)
    segments, names = parts[0::2], parts[1::2]
    if len(names) != len(controls):
        raise ValueError(f'{label}: {len(names)} placeholder(s) but the Japanese text has {len(controls)} '
                         f'control token(s) ({", ".join(f"{token:#06x}" for token in controls) or "none"}); '
                         f'every control needs exactly one placeholder, in order')
    for name, token in zip(names, controls, strict=True):
        check_placeholder(name, token, label)
    wide = width >= WIDE_LINE
    cost_of = [cost(token) for token in controls]
    tokens, columns = [], 0
    for index, segment in enumerate(segments):
        pending = len(controls) - index
        cap = (width if wide else MAX_RECORD_TOKENS) - len(tokens) - pending
        if not wide:
            cap = min(cap, WINDOW_COLUMNS - columns - sum(cost_of[index:]))
        last = index == len(controls)
        limit = (cap if wide else cap - 1) if last else None  # only the segment that ends the line may be native
        size = segment_cells(segment, layout, limit)
        if size > cap:
            raise ValueError(f'{label}: text {segment!r} needs {size} cells but only {max(cap, 0)} remain on the '
                             f'line after reserving {sum(cost_of)} column(s) for {len(controls)} native '
                             f'control(s) (name width {cost.worst}); shorten it')
        tokens.extend(encode_segment(segment, glyphs, layout, tile_tokens, label, limit))
        columns += size
        if index < len(controls):
            tokens.append(controls[index])
            columns += cost_of[index]
    return tokens


def assign_controls(lines, original_lines, pooled, label):
    """{line index: controls} for the English lines that carry placeholders.

    Per line (english_lines): a line's placeholders stand for exactly the controls of the Japanese line at the
    same index. Pooled (wrapped text, where words move between lines): the k-th placeholder of the
    record stands for the k-th control of the lines being rewritten; the totals must match.
    """
    marked = [index for index, line in enumerate(lines) if has_placeholders(line)]
    if not marked:
        return {}
    if not pooled:
        return {index: line_controls(original_lines[index], label, index) for index in marked}
    pool = [token for index, (line, original) in enumerate(zip(lines, original_lines))
            if line is not None for token in line_controls(original, label, index)]
    assigned = {}
    for index in marked:
        count = len(PLACEHOLDER.findall(lines[index]))
        assigned[index], pool = pool[:count], pool[count:]
        if len(assigned[index]) != count:
            raise ValueError(f'{label} line {index + 1}: more placeholders than the record has native controls')
    if pool:
        raise ValueError(f'{label}: {len(pool)} native control(s) have no placeholder; the English must keep '
                         f'every control of the lines it rewrites')
    return assigned


def plan_line_lengths(contents, widths, label, cost=None):
    """Per-line token counts and the surplus that must go elsewhere: (lengths, surplus).

    The scenario VM needs only the record's total token count. `contents` holds each text line's
    unpadded tokens (None for retained lines), `widths` the original cells of every line. A line
    keeps its width up to 16 cells. A 17-cell original line is cut to 16 cells, unless its text
    itself fills 17 cells and the 17th token is a native punctuation glyph (0x10..0x1f), which the
    window accepts. The cut cell is surplus, placed by `place_surplus`.

    A line with native controls is measured in columns (`cost`): a name reference takes its reserved
    name width, so such a line holds fewer tokens. Text that needs more tokens than the original line had
    makes the surplus negative; `place_surplus` takes the tokens back from padding elsewhere.
    """
    lengths, surplus = [], 0
    for index, (content, width) in enumerate(zip(contents, widths)):
        if content is None:
            lengths.append(None)
            continue
        if width >= WIDE_LINE:
            lengths.append(width)
            continue
        extra = columns_of(content, cost) - len(content)
        cap = TEXT_CELLS - extra
        if len(content) > cap:
            hit = layout_violation(content, cost)
            if hit:
                raise ValueError(f'{label} line {index + 1}: the text fills {len(content) + extra} cells, but a '
                                 f'{WINDOW_COLUMNS}-column window holds {TEXT_CELLS} ordinary cells per line '
                                 f'(token {hit[1]:#06x} in column {hit[0] + 1} would wrap; only punctuation '
                                 f'glyphs 0x10-0x1f fit the last column); shorten the line')
            lengths.append(len(content))
        else:
            lengths.append(max(len(content), min(width, cap)))
        surplus += width - lengths[-1]
    return lengths, surplus


def place_surplus(lengths, surplus, last_is_text, widths, label, caps=None, contents=None):
    """Spread surplus cells over generated lines with room; return (lengths, tail).

    Lines with the most room go first, later lines on ties. What no line can take is `tail`,
    blank tokens appended after the record's final text line. They wrap to the row(s) below
    and are never followed by an F000, so no blank line appears. That is only done when the
    final line is generated text and either the wrapped blanks stay inside the window rows or
    the tail is the very last token (measured: a lone final blank that reaches row 3 ends the
    record without a page wait, record_harness probes I/J).

    `caps` is each line's token capacity (16 minus the extra columns its controls take). A negative
    surplus (lines with controls needing more tokens than they had) is taken from the padding of
    lines that have some. A final line holding a name reference is as wide as its worst-case reservation
    here; a shorter runtime name only moves the trailing blanks earlier, never onto more rows.
    """
    lengths = list(lengths)
    caps = caps or [TEXT_CELLS] * len(lengths)
    while surplus < 0:
        slack = [(length - len(contents[index]), index) for index, length in enumerate(lengths)
                 if length is not None and contents[index] is not None and widths[index] < WIDE_LINE
                 and length > len(contents[index])]
        if not slack:
            raise ValueError(f'{label}: the text needs {-surplus} more token(s) than the record has; every other '
                             f'line is already tight (original line widths {widths}); shorten it')
        _, index = max(slack)
        lengths[index] -= 1
        surplus += 1
    while surplus:
        room = [(caps[index] - length, index) for index, length in enumerate(lengths)
                if length is not None and length < caps[index]]
        if not room:
            break
        _, index = max(room)
        lengths[index] += 1
        surplus -= 1
    if surplus:
        final_row = len(lengths) - 1

        def tail_fits(count):
            return last_is_text and (count == 1 or (final_row + 1 < WINDOW_ROWS and count < TEXT_CELLS))

        if not tail_fits(surplus):
            # Last resort: a line that ends in a native punctuation token may take a 17th token. The padding
            # blanks go in front of the punctuation (which stays in the last column the window accepts).
            for index, length in enumerate(lengths):
                if surplus and not tail_fits(surplus) and (
                        length is not None and contents is not None and contents[index]
                        and length == caps[index] and 0x10 <= contents[index][-1] <= 0x1f):
                    lengths[index] += 1
                    surplus -= 1
            if surplus and not tail_fits(surplus):
                raise ValueError(f'{label}: no layout fits: {surplus} padding cell(s) cannot be placed. Every text '
                                 f'line holds {TEXT_CELLS} cells already (a {WINDOW_COLUMNS}-column window wraps any '
                                 f'ordinary token in the last column) and trailing blanks after the last line would '
                                 f'open an extra page; original line widths {widths}')
    return lengths, surplus


def capacity_measure(layout, width, label, cost=None):
    """(measure(text, limit), capacity) in cells (proportional) or characters (native, paired) for `width` native cells.

    Proportional text is measured in whole 13 px cells (TILE_ADVANCE). It is all tiles, except that text
    which needs more than `limit` ordinary cells (default: a window line's 16) and ends in a single . ? !
    measures as its body tiles plus one native punctuation token (see proportional_plan). Text with
    {placeholders} is measured in columns: each text segment is its own tile run (rounded up to whole
    cells, or pairs) and each placeholder takes the columns its control reserves.
    """
    cost = cost or DynamicColumns()
    paired = layout == 'paired'
    unit = 2 if paired else 1

    def measure(text, limit=TEXT_CELLS):
        if not PLACEHOLDER.search(text):
            return proportional_cells(text, False, limit) if layout == 'proportional' else len(text)
        total = 0
        parts = PLACEHOLDER.split(text)
        for index, part in enumerate(parts):
            if index % 2:
                total += cost.placeholder(part) * unit
            else:
                ends_line = index == len(parts) - 1
                total += segment_cells(part, layout, limit - total if ends_line else None) * unit
        return total

    return measure, width * unit


def wrap_paragraphs(paragraphs, widths, layout, label, cost=None):
    """Greedy word wrap into lines of the given cell widths; leftover lines are ''.

    Words are never split: a word wider than the (empty) line it lands on is an error.
    """
    measure = capacity_measure(layout, 1, label, cost)[0]
    capacities = [capacity_measure(layout, width, label, cost)[1] for width in widths]
    out = []

    def fits(text, index):
        # The 17th column of a window line takes a native punctuation token (0x10..0x1f), never a tile.
        capacity = capacities[index]
        limit = capacity if layout == 'proportional' else TEXT_CELLS
        used = measure(text, limit)
        if used <= capacity:
            return True
        return (layout == 'proportional' and capacity == TEXT_CELLS and used == capacity + 1
                and _NATIVE['level'] >= LEVEL_NATIVE and split_punctuation(text.rstrip(' '), layout)[1] is not None)

    def fail(reason):
        raise ValueError(f'{label}: {reason}; line capacities {capacities}, '
                         f'wrapped widths {[measure(text) for text in out]}')

    for paragraph in paragraphs:
        if not isinstance(paragraph, str):
            raise ValueError(f'{label}: paragraphs must be strings')
        for hard in paragraph.split('\n'):
            words = hard.split()
            if len(out) >= len(capacities):
                fail(f'text does not fit {len(capacities)} lines')
            current = ''
            for word in words:
                trial = f'{current} {word}' if current else word
                if fits(trial, len(out)):
                    current = trial
                    continue
                if not current:
                    fail(f'word {word!r} ({measure(word)}) exceeds line {len(out) + 1}')
                out.append(current)
                if len(out) >= len(capacities):
                    fail(f'text does not fit {len(capacities)} lines (next word {word!r})')
                if not fits(word, len(out)):
                    fail(f'word {word!r} ({measure(word)}) exceeds line {len(out) + 1}')
                current = word
            out.append(current)
    return out + [''] * (len(capacities) - len(out))


class WrapUnsupported(ValueError):
    """The record has controls inside text lines; it stays on english_lines."""


def dynamic_line(tokens):
    return not tokens or all(token >= 2048 for token in tokens)


def wants_wrap(row, wrap, reflow, label):
    """Wrapping is opt-in: a "wrap" flag, a list-valued "english", or the builder switches."""
    explicit = row.get('wrap')
    if explicit is not None and type(explicit) is not bool:
        raise ValueError(f'{label}: wrap must be a boolean')
    english = row.get('english')
    if explicit is False:
        if isinstance(english, list):
            raise ValueError(f'{label}: a list-valued english requires wrapping')
        return False
    if isinstance(english, list) or explicit is True:
        return True
    if isinstance(english, str):
        return wrap
    return 'english_lines' in row and reflow


SPEAKER_OPEN = 0x0008  # the native 【 glyph (translation/japanese-font-map.json)


def speaker_line(row, first_line=()):
    """The record's first line is a 【…】 speaker label.

    Read from the row's Japanese when it has it; the published rows leave the
    Japanese blank, so otherwise from the record's own first token."""
    japanese = str((row.get('japanese') or [''])[0])
    if japanese:
        return japanese.startswith('\u3010')
    return bool(first_line) and first_line[0] == SPEAKER_OPEN


def wrap_row(row, original_lines, layout, label, reflow):
    """Wrap a row's free text into the record's existing lines; returns english_lines.

    Lines that stay as they are (None entries): control-only or empty native lines, and
    any line the row's english_lines marks None. Text never crosses them. A record with
    controls mixed into a text line raises WrapUnsupported.
    """
    given = row.get('english_lines') if isinstance(row.get('english_lines'), list) else None
    if given is not None and len(given) != len(original_lines):
        raise ValueError(f'{label}: expected {len(original_lines)} lines')
    uses_placeholders = row_uses_placeholders(row)
    cost = dynamic_columns(row, label) if uses_placeholders else None
    kinds = []
    for index, original_line in enumerate(original_lines):
        if dynamic_line(original_line) or (given is not None and given[index] is None):
            kinds.append('barrier')
        elif any(token >= 2048 for token in original_line):
            if not uses_placeholders:
                raise WrapUnsupported(f'{label}: line {index + 1} mixes text and controls; use english_lines')
            line_controls(original_line, label, index)
            kinds.append('text')
        else:
            kinds.append('text')

    def cells(index):
        # Budget wrapping: a window line takes up to 16 ordinary columns whatever its Japanese width; only the
        # record's total token count has to stay, which plan_line_lengths/place_surplus settle afterwards.
        # A line with controls is limited by columns, not by its token count (a name is one token).
        return line_cells(len(original_lines[index]))
    source = row.get('english')
    from_lines = not isinstance(source, (str, list))
    if from_lines and not (reflow and given is not None):
        raise ValueError(f'{label}: wrapping needs "english" text')
    speaker = row.get('speaker')
    paragraphs = None
    if not from_lines:
        paragraphs = list(source) if isinstance(source, list) else [source]
    if speaker is None and kinds[0] == 'text' and speaker_line(row, original_lines[0]):
        if given is not None:
            speaker = given[0]
        elif isinstance(source, str):
            # Legacy convention: the first "\n"-separated segment is the native speaker line.
            speaker, _, rest = source.partition('\n')
            paragraphs = [rest]
        else:
            raise ValueError(f'{label}: record starts with a speaker label; give "speaker"')
    result = [None] * len(original_lines)
    first = 0
    if speaker is not None:
        if kinds[0] != 'text':
            raise ValueError(f'{label}: speaker given but line 1 is not a text line')
        measure, capacity = capacity_measure(layout, cells(0), label, cost)
        if measure(speaker) > capacity:
            raise ValueError(f'{label}: speaker {speaker!r} needs {measure(speaker)} but line 1 holds {capacity}')
        result[0] = speaker
        first = 1
    regions, run = [], []
    for index in range(first, len(original_lines)):
        if kinds[index] == 'text':
            run.append(index)
        elif run:
            regions.append(run)
            run = []
    if run:
        regions.append(run)
    if from_lines:
        groups = [[' '.join(given[i] for i in indices)] for indices in regions]
    else:
        groups, group = [], []
        for paragraph in paragraphs:
            if paragraph is None:
                groups.append(group)
                group = []
            else:
                group.append(paragraph)
        groups.append(group)
        if len(regions) <= 1:
            groups = [g for g in groups if g]
        if len(groups) != len(regions):
            raise ValueError(f'{label}: record has {len(regions)} text regions separated by null/control '
                             f'lines; "english" must be a list with {len(regions)} groups split by null')
    for indices, group in zip(regions, groups):
        wrapped = wrap_paragraphs(group, [cells(i) for i in indices], layout,
                                  f'{label} lines {indices[0] + 1}-{indices[-1] + 1}', cost)
        for index, text in zip(indices, wrapped):
            result[index] = text
    return result


# Opcode 32 menus. The scenario handler (0x06063810..0x06063808, opcode byte 32; r4 = block 0x06097eac)
# reads the BE16 item count P after the skip operand and stores 10 in block+4, which 0x0604e398 copies to
# 0x0608c086: the cells per item. The record's token count is P * 10 (the loader 0x0604e69c caps it at
# P * cells; every disc record has exactly P * 10 tokens, one line, no F000). The draw routine 0x0604e77c
# walks the flat token run, ignores tokens >= 0xF000, starts a new item every 10 cells (0x0604e858..0x0604e8b0,
# 0x0608c06e counts cells in the item, 0x0608c07a the item) and places a cell at x = cell-in-item * 13 px,
# y from the item number (0x0604ef5a mode 3, 12 px per row). Every item is therefore its own 10-cell row
# of the menu window; the sprite handle changes after 8 cells only to batch the sprites. The 17-column
# dialogue rule does not apply. Items are cut by this 10-cell grid, NOT by blanks: records have items
# without any blank between them ("...努力する彼らに殺される?") and items with an inner blank ("神々達の歴史 上巻").
MENU_ITEM_CELLS = 10


def encode_columns(row, original_lines, glyphs, layout, tile_tokens, label):
    """Complete token lines for an opcode 32 menu row's "english_columns" (one option list per line).

    Each option is encoded within the span that starts where the Japanese option starts (its first
    non-blank token inside its 10-cell item) and ends with the item; every other cell stays a native blank.
    """
    spec = row['english_columns']
    if 'english' in row or 'english_lines' in row:
        raise ValueError(f'{label}: english_columns replaces english/english_lines; give one of them')
    if not isinstance(spec, list) or len(spec) != len(original_lines):
        raise ValueError(f'{label}: english_columns needs one entry per line ({len(original_lines)}); '
                         f'use null to keep a line')
    item_cells = row.get('item_cells', MENU_ITEM_CELLS)
    if type(item_cells) is not int or item_cells <= 0:
        raise ValueError(f'{label}: item_cells must be a positive integer')
    blank = glyphs[' ']
    blanks = {0x0020, blank}
    lines = []
    for line_index, (entry, original) in enumerate(zip(spec, original_lines)):
        where = f'{label} line {line_index + 1}'
        if entry is None:
            lines.append(list(original))
            continue
        if any(token >= 2048 for token in original):
            raise ValueError(f'{where}: a menu line with control tokens cannot use english_columns')
        if not original or len(original) % item_cells:
            raise ValueError(f'{where}: {len(original)} cells are not a whole number of {item_cells}-cell menu '
                             f'items; set item_cells or use english_lines')
        items = []
        for first in range(0, len(original), item_cells):
            chunk = original[first:first + item_cells]
            lead = next((index for index, token in enumerate(chunk) if token not in blanks), None)
            items.append((first, chunk, lead))
        starts = [first + lead for first, _, lead in items if lead is not None]
        if not isinstance(entry, list) or len(entry) != len(starts):
            raise ValueError(f'{where}: english_columns needs {len(starts)} option(s), one per Japanese option, '
                             f'which start at cells {starts}')
        options = iter(entry)
        line, number = [], 0
        for first, chunk, lead in items:
            if lead is None:
                line.extend(chunk)
                continue
            number += 1
            text = next(options)
            if text is None:
                line.extend(chunk)
                continue
            span = item_cells - lead
            content = encode_content(text, span, glyphs, layout, tile_tokens,
                                     f'{where} option {number} (cell {first + lead}, span {span} cells)')
            line.extend([blank] * lead + content + [blank] * (span - len(content)))
        lines.append(line)
    return lines


# A retained speaker line 【 F1xx 】 (font glyphs 0x0008 / 0x001e, translation/japanese-font-map.json): the
# Japanese label brackets around a runtime name. English speaker labels carry no brackets.
NAME_BRACKETS = (0x0008, 0x001e)


def unbracketed(line, blank=0x0020):
    """[F1xx, blank, blank] for a retained 【 F1xx 】 speaker line (same token count, name first), else the line."""
    if len(line) == 3 and (line[0], line[2]) == NAME_BRACKETS and 0xF100 <= line[1] <= 0xF1FF:
        return [line[1], blank, blank]
    return line


def replace_messages(scenario, rows, glyphs, paired_tokens=None, *, record_stride=None,
                     layout='rows', wrap=False, reflow=False, report=None, layout_notes=None, failures=None,
                     unbracket_names=False):
    """Encode message rows into their hash-checked counted records. unbracket_names: a retained (null) line
    that is exactly 【 F1xx 】 becomes the name and two blanks (see unbracketed)."""
    output = bytearray(scenario)
    occupied = set()
    expanded_rows = [dict(row, member=member) for row in rows
                     for member in (row['member'], *row.get('also_members', []))]

    def edit_pass(row):
        index, offset = row['member'], row['offset']
        label = f'member {index} offset {offset:#x}'
        start, end = read_member(scenario, index)
        first_offset = 0 if record_stride else 16
        if offset < first_offset or offset % (record_stride or 2) or start + offset + 2 > end:
            raise ValueError(f'{label}: invalid record offset')
        record = start + offset
        count = struct.unpack_from('>H', scenario, record)[0]
        limit = record + 2 + 2 * count
        if not 0 < count <= MAX_RECORD_TOKENS or limit > end or (record_stride and limit > record + record_stride):
            raise ValueError(f'{label}: invalid token count')
        if 'max_end' in row and limit - start > row['max_end']:
            raise ValueError(f'{label}: the record overruns its field (ends at member offset {limit - start:#x}, '
                             f'field ends at {row["max_end"]:#x})')
        raw = scenario[record:limit]
        if hashlib.sha256(raw).hexdigest() != row['source_sha256']:
            raise ValueError(f'{label}: original record hash mismatch')
        if occupied.intersection(range(record, limit)):
            raise ValueError(f'{label}: overlapping message edits')
        original = struct.unpack_from(f'>{count}H', raw, 2)
        original_lines = [[]]
        for token in original:
            if token == 0xf000:
                original_lines.append([])
            else:
                original_lines[-1].append(token)
        row_mode = row_layout(row, label, layout)
        if 'english_columns' in row:
            columns = encode_columns(row, original_lines, glyphs, row_mode, paired_tokens, label)
            tokens = []
            for line_index, line in enumerate(columns):
                if line_index:
                    tokens.append(0xf000)
                tokens.extend(line)
            if len(tokens) != count or any(len(line) != len(original) for line, original in zip(columns, original_lines)):
                raise ValueError(f'{label}: message allocation changed')
            struct.pack_into(f'>{count}H', output, record + 2, *tokens)
            occupied.update(range(record, limit))
            return
        lines = None
        wrapped = False
        if wants_wrap(row, wrap, reflow, label):
            explicit = row.get('wrap') is True or isinstance(row.get('english'), list)
            try:
                lines = wrap_row(row, original_lines, row_mode, label, reflow or row.get('wrap') is True)
                wrapped = True
                if report is not None:
                    report.append(dict(row=label, wrapped=True))
            except WrapUnsupported as exc:
                # Builder-wide switches leave such records to their reviewed english_lines.
                if explicit or not ('english_lines' in row or isinstance(row.get('english'), str)):
                    raise
                if report is not None:
                    report.append(dict(row=label, wrapped=False, reason=str(exc)))
        if lines is None:
            lines = row['english_lines'] if 'english_lines' in row else row['english'].split('\n')
        if not isinstance(lines, list) or len(lines) != len(original_lines):
            raise ValueError(f'{label}: expected {len(original_lines)} lines')
        contents = []
        # Inline placeholders ({f101}, {name}...) are opt-in by line content; other rows never reach this.
        cost = dynamic_columns(row, label) if row_uses_placeholders(row) else None
        assigned = assign_controls(lines, original_lines, wrapped, label) if cost else {}
        for line_index, (line, original_line) in enumerate(zip(lines, original_lines)):
            # A null line retains the exact tokens, including dynamic names.
            if line is None:
                contents.append(None)
                continue
            if line_index in assigned:
                contents.append(encode_control_line(line, assigned[line_index], cost, len(original_line), glyphs,
                                                    row_mode, paired_tokens, f'{label} line {line_index + 1}'))
                continue
            if any(token >= 2048 for token in original_line) and not (cost and wrapped):
                raise ValueError(f'{label}: line {line_index + 1} contains control tokens and must be retained')
            budget = wrapped or row.get('borrow') is True  # row "borrow": lines may take tokens from other lines' padding
            contents.append(encode_content(line, line_cells(len(original_line)) + (0 if len(original_line) >= WIDE_LINE else 1)
                                           if budget else reachable_cells(len(original_line)), glyphs, row_mode,
                                           paired_tokens, f'{label} line {line_index + 1}'))
        widths = [len(line) for line in original_lines]
        lengths, surplus = plan_line_lengths(contents, widths, label, cost)
        caps = [TEXT_CELLS - (columns_of(content, cost) - len(content)) if content is not None and cost else TEXT_CELLS
                for content in contents]
        lengths, tail = place_surplus(lengths, surplus, contents[-1] is not None, widths, label, caps, contents)
        if tail and layout_notes is not None:
            layout_notes.append(dict(row=label, tail_blanks=tail))
        tokens = []
        for line_index, (content, original_line, length) in enumerate(zip(contents, original_lines, lengths)):
            if line_index:
                tokens.append(0xf000)
            if content is None:
                retained = unbracketed(original_line, glyphs[' ']) if unbracket_names else original_line
                if retained is not original_line and layout_notes is not None:
                    layout_notes.append(dict(row=label, unbracketed_name_line=line_index + 1))
                tokens.extend(retained)
                continue
            if length > caps[line_index] and content and 0x10 <= content[-1] <= 0x1f:
                # punctuation in the 17th column: the padding stands in front of it
                line_tokens = content[:-1] + [glyphs[' ']] * (length - len(content)) + content[-1:]
            else:
                line_tokens = content + [glyphs[' ']] * (length - len(content))
            hit = None if len(original_line) >= WIDE_LINE else layout_violation(line_tokens, cost)
            if hit:
                raise ValueError(f'{label} line {line_index + 1}: token {hit[1]:#06x} in column {hit[0] + 1} would '
                                 f'wrap in the {WINDOW_COLUMNS}-column native window')
            tokens.extend(line_tokens)
            if tail and line_index == len(lengths) - 1:
                tokens.extend([glyphs[' ']] * tail)
        if len(tokens) != count:
            raise ValueError(f'{label}: message allocation changed')
        struct.pack_into(f'>{count}H', output, record + 2, *tokens)
        occupied.update(range(record, limit))

    def edit(row):
        """Try the LAYOUT_PASSES in order and keep the first that places the row. The first pass draws every line
        in tiles at the normal spacing, so a wrapped line that would need the 17th column moves its last word
        down when the record's lines and token budget allow it. Later passes allow a tighter spacing for a line
        over 16 cells, then the native punctuation token in the 17th column, then that token for every final
        . ? ! (padding in front of it), and last an ellipsis split."""
        mark = len(paired_tokens) if paired_tokens is not None else 0
        sizes = (len(report) if report is not None else 0, len(layout_notes) if layout_notes is not None else 0)
        error = None
        for level, prefer, ellipsis in LAYOUT_PASSES:
            _NATIVE.update(level=level, prefer=prefer, ellipsis=ellipsis)
            _USED.update(tight=0, native=0)
            try:
                edit_pass(row)
            except ValueError as exc:
                error = error or exc
                while paired_tokens is not None and len(paired_tokens) > mark:
                    paired_tokens.popitem()
                if report is not None:
                    del report[sizes[0]:]
                if layout_notes is not None:
                    del layout_notes[sizes[1]:]
                continue
            else:
                if layout_notes is not None and (_USED['tight'] or _USED['native']):
                    where = f'member {row["member"]} offset {row["offset"]:#x}'
                    note = dict(row=where, layout_pass=('tight', 'native', 'native_padding', 'ellipsis_split')[
                        LAYOUT_PASSES.index((level, prefer, ellipsis)) - 1])
                    if _USED['tight']:
                        note['tight_spacing_lines'] = _USED['tight']
                    if _USED['native']:
                        note.update(native_punctuation=True, native_punctuation_lines=_USED['native'])
                    if ellipsis:
                        note['ellipsis_split'] = 'no other layout fits; the last dot is the native glyph'
                    layout_notes.append(note)
                return
            finally:
                _NATIVE.update(level=LEVEL_NATIVE, prefer=False, ellipsis=False)
        raise error from None

    for row in expanded_rows:
        guarded(row, edit, paired_tokens, failures)
    return bytes(output)


# ------------------------------------------------------------------------------------------------ voice
# Voice-only subtitles (--voice-subtitle-rows, translation/system/voice-subtitles.json). Script cues
# "54 index flag; 55; <next>" play a clip with no message. sd_voice_entry.c hooks opcode 55 and, for a listed
# clip index whose following opcode byte is <next>, runs a side script from the SD program:
#   55; 21 01 pad <counted record>; 56; 24; 53
# (the hook switches 21/56 to 22/23 when VOICE is off). Each record is encoded by replace_messages against a
# blank template, so its tiles join the shared tile table like any scenario row.
VOICE_ROWS_MEMBER = 0  # member of the one-record template archive
VOICE_SPEAKER_DYNAMIC = '{f101}'  # the master's name, as in the source scenes (F101 speaker line)
VOICE_TEXT_CELLS = TEXT_CELLS  # 16: a 17-cell line would push final punctuation to column 17
OP_VOICE_LOAD, OP_VOICE_PLAY, OP_VOICE_WAIT = 0x36, 0x37, 0x38
OP_MESSAGE_AUTO, OP_CLOSE, OP_VOICE_RETURN = 0x15, 0x18, 0x35
# T-20115G V1.001 1ST.BIN words the hook depends on (address, BE32), checked here against the disc and again
# by the SD program before it patches table slots 53 (0x0607b260) and 55 (0x0607b268): VM table slots of
# opcodes 21-24 and 53-56, the dispatcher's table call and opcode fetch, its table/cursor literals, the opcode
# 55/56/21/22/23/24 handlers, the opcode 54 voice index cell and the loader's VOICE config test.
VOICE_CHECKS = (
    (0x0607b1e0, 0x060635e2), (0x0607b1e4, 0x06063638), (0x0607b1e8, 0x06063690), (0x0607b1ec, 0x060636ac),
    (0x0607b260, 0x00000000), (0x0607b264, 0x06063b10), (0x0607b268, 0x06063b60), (0x0607b26c, 0x06063b8a),
    (0x06062ea0, 0xd3204808), (0x06062ea4, 0x383c6082), (0x06062ea8, 0x20088904), (0x06062eac, 0x6282420b),
    (0x06062f24, 0x0607b18c), (0x06062edc, 0x0607e270), (0x06062f44, 0x63b27301), (0x06062f48, 0x2b3273ff),
    (0x06062f4c, 0x62302c20),
    (0x06063b60, 0x4f22d329), (0x06063b64, 0x430b0009), (0x06063b68, 0x88088904), (0x06063b6c, 0xd326430b),
    (0x06063b70, 0x00098810), (0x06063b74, 0x8b05d325), (0x06063b78, 0x430b0009), (0x06063b7c, 0x4f26000b),
    (0x06063b80, 0xe000e001), (0x06063b84, 0x4f26000b), (0x06063c08, 0x06057166), (0x06063c0c, 0x06056aa4),
    (0x06063b2c, 0xd333430b), (0x06063b30, 0x2202d133), (0x06063bf8, 0x06097ea4),
    (0x060568e8, 0x0607e264), (0x06056858, 0x62327204), (0x0605685c, 0x61212118), (0x06056860, 0x891e50f1),
    (0x060635e4, 0x2fd64f22), (0x060635e8, 0xdd5bde5c), (0x060635fc, 0x430b0009), (0x06063600, 0x62d2640c),
    (0x06063604, 0xd357324c), (0x06063608, 0x2d226423), (0x06063624, 0xd252e100), (0x06063628, 0x63222d32),
    (0x0606362c, 0x2e1260e2), (0x06063758, 0x0607e270), (0x06063770, 0x0608c130), (0x06063760, 0x06062fe2),
    (0x06063638, 0x2fe62fd6), (0x06063650, 0xd343430b), (0x06063654, 0x0009640c), (0x06063658, 0x62d2324c),
    (0x0606365c, 0x2d226423), (0x06063690, 0x4f22d339), (0x06063694, 0x430b0009), (0x060636ac, 0x4f22d333),
    (0x060636b0, 0x430b0009), (0x06063b8c, 0xd2206322), (0x06063b90, 0x734a6131), (0x06063ba4, 0x430b0009),
    (0x06063ba8, 0x88018b02))


def check_voice_executable(executable, load_address, label='1ST.BIN'):
    """Fail unless every VOICE_CHECKS word of the executable holds its V1.001 value."""
    for address, word in VOICE_CHECKS:
        offset = address - load_address
        if not 0 <= offset <= len(executable) - 4 or struct.unpack_from('>I', executable, offset)[0] != word:
            raise ValueError(f'{label}: word at {address:#010x} differs from T-20115G V1.001 (voice hook)')


def check_voice_cue(scenario, row, label):
    """The row's script cue must be "54 <voice_index> flag; 55; <next_opcode>" in the original SCENARIO.DAT."""
    start, end = read_member(scenario, row['member'])
    at = start + row['offset']
    if not start + 16 <= at <= end - 11:
        raise ValueError(f'{label}: cue offset outside member {row["member"]}')
    if (scenario[at] != OP_VOICE_LOAD or struct.unpack_from('>I', scenario, at + 1)[0] != row['voice_index']
            or scenario[at + 9] != OP_VOICE_PLAY or scenario[at + 10] != row['next_opcode']):
        raise ValueError(f'{label}: script bytes are not 54 {row["voice_index"]}; 55; {row["next_opcode"]}')


def voice_template(speaker, glyphs):
    """Blank counted record the subtitle is encoded into: optional speaker line + two 16-cell text lines."""
    blank = glyphs[' ']
    lines = [[blank] * VOICE_TEXT_CELLS, [blank] * VOICE_TEXT_CELLS]
    if speaker == VOICE_SPEAKER_DYNAMIC:
        lines.insert(0, [NAME_BRACKETS[0], 0xF101, NAME_BRACKETS[1]])
    elif speaker is not None:
        lines.insert(0, [blank] * 12)
    tokens = []
    for index, line in enumerate(lines):
        tokens += ([0xF000] if index else []) + line
    return tokens


def encode_voice_record(row, glyphs, tile_tokens, label, **options):
    """Counted record (BE16 count + tokens) of a voice subtitle row, through replace_messages."""
    speaker, english = row.get('speaker'), row['english']
    if not isinstance(english, str) or not english.strip():
        raise ValueError(f'{label}: english must be text')
    tokens = voice_template(speaker, glyphs)
    raw = struct.pack(f'>H{len(tokens)}H', len(tokens), *tokens)
    archive = bytearray(4096)
    archive[:4] = b'CMP '
    struct.pack_into('>HH', archive, 8, 1, 1)
    struct.pack_into('>HH', archive, 16, 1, 1)
    archive[2048 + 16:2048 + 16 + len(raw)] = raw
    message = dict(member=VOICE_ROWS_MEMBER, offset=16, source_sha256=hashlib.sha256(raw).hexdigest(),
                   english=english, wrap=True)
    if speaker == VOICE_SPEAKER_DYNAMIC:
        message['english_lines'] = [None, '', '']
    elif speaker is not None:
        message['speaker'] = speaker
    options = dict(options, wrap=True, unbracket_names=True, report=None, layout_notes=None)
    encoded = replace_messages(bytes(archive), [message], glyphs, tile_tokens, **options)
    record = encoded[2048 + 16:2048 + 16 + len(raw)]
    if record == raw:
        raise ValueError(f'{label}: the subtitle encoded to the blank template')
    return record


def voice_script(record):
    """55; 21 skip=1 pad <record>; 56; 24; 53 (4-byte multiple; the record starts 2-aligned at +4)."""
    script = bytes((OP_VOICE_PLAY, OP_MESSAGE_AUTO, 1, 0)) + record + bytes((OP_VOICE_WAIT, OP_CLOSE, OP_VOICE_RETURN))
    return script + bytes(-len(script) % 4), len(script)


def build_voice_subtitles(scenario, executable, load_address, rows, glyphs, tile_tokens, *, failures=None,
                          **options):
    """Encode the voice rows; returns (cues, scripts) for write_voice_source. Rows without english are skipped."""
    check_voice_executable(executable, load_address)
    cues, scripts, seen = [], bytearray(), set()

    def edit(row):
        label = f'voice {row["voice_index"]} (member {row["member"]} offset {row["offset"]:#x})'
        check_voice_cue(scenario, row, label)
        key = (row['voice_index'], row['next_opcode'])
        if key in seen:
            raise ValueError(f'{label}: duplicate voice cue')
        record = encode_voice_record(row, glyphs, tile_tokens, label, **options)
        script, length = voice_script(record)
        if len(scripts) + len(script) > 0xffff:
            raise ValueError(f'{label}: voice scripts exceed 64 KiB')
        seen.add(key)
        cues.append(dict(voice=row['voice_index'], next_opcode=row['next_opcode'], offset=len(scripts), length=length,
                         tokens=(len(record) - 2) // 2, member=row['member'], cue_offset=row['offset']))
        scripts.extend(script)

    for row in rows:
        if row.get('english') is None:
            continue
        guarded(row, edit, tile_tokens, failures)
    return cues, bytes(scripts)


def write_voice_source(path, cues, scripts):
    with path.open('x') as source:
        source.write('#include "roo.h"\n\n/* Generated by build_sd.py --voice-subtitle-rows. */\n'
                     'struct bm_voice_cue { roo_u16 voice; roo_u8 next_opcode; roo_u8 reserved; roo_u16 offset; '
                     'roo_u16 length; };\n\nconst struct bm_voice_cue bm_voice_cues[] = {\n')
        for cue in cues:
            source.write(f'    {{{cue["voice"]}u, {cue["next_opcode"]}u, 0u, {cue["offset"]}u, {cue["length"]}u}},'
                         f' /* member {cue["member"]} offset {cue["cue_offset"]:#x} */\n')
        source.write(f'}};\nconst roo_u32 bm_voice_cue_count = {len(cues)}u;\n\n'
                     'roo_u8 bm_voice_scripts[] __attribute__((aligned(4))) = {\n')
        for start in range(0, len(scripts), 16):
            source.write('    ' + ', '.join(f'{value:#04x}' for value in scripts[start:start + 16]) + ',\n')
        source.write(f'}};\nconst roo_u32 bm_voice_script_bytes = {len(scripts)}u;\n\n'
                     'const roo_u32 bm_voice_checks[][2] = {\n')
        for address, word in VOICE_CHECKS:
            source.write(f'    {{{address:#010x}u, {word:#010x}u}},\n')
        source.write(f'}};\nconst roo_u32 bm_voice_check_count = {len(VOICE_CHECKS)}u;\n')


def write_paired_font(path, pairs):
    sys.path.insert(0, str(HERE.parent / 'research'))
    from paired_tiles import render_pairs

    if all(isinstance(key, str) for key in pairs):
        rendered_pairs, tiles = render_pairs(''.join(pairs))
        if rendered_pairs != list(pairs):
            raise ValueError('Paired font order differs from encoded tokens')
    else:
        # Mixed table: str keys are ASCII pairs, bytes keys are finished proportional tiles.
        tiles = [key if isinstance(key, bytes) else render_pairs(key)[1][0] for key in pairs]
    with path.open('x') as source:
        source.write('#include "roo.h"\n\nconst roo_u32 bm_paired_tiles[][24] = {\n')
        for tile in tiles:
            words = struct.unpack('>24I', tile)
            source.write('    {' + ', '.join(f'{value:#010x}u' for value in words) + '},\n')
        source.write(f'}};\nconst roo_u32 bm_paired_count = {len(tiles)}u;\n')


def replace_executable_labels(executable, rows, glyphs, paired_tokens=None, *, layout='rows', failures=None):
    """Fixed-width labels of 1ST.BIN. A None entry of english_labels keeps that label's cells byte for byte."""
    output = bytearray(executable)
    occupied = set()

    def edit(row):
        offset = row['offset']
        if type(offset) is not int or offset < 0 or offset % 2 or offset + 2 > len(executable):
            raise ValueError('Invalid executable text offset')
        label = f'1ST.BIN offset {offset:#x}'
        count = struct.unpack_from('>H', executable, offset)[0]
        end = offset + 2 + count * 2
        if not 0 < count <= 64 or end > len(executable):
            raise ValueError(f'{label}: invalid token count')
        record = executable[offset:end]
        if hashlib.sha256(record).hexdigest() != row['source_sha256']:
            raise ValueError(f'{label}: original record hash mismatch')
        original = struct.unpack_from(f'>{count}H', record, 2)
        if any(token >= 2048 for token in original):
            raise ValueError(f'{label}: executable label contains a control token')
        if occupied.intersection(range(offset, end)):
            raise ValueError(f'{label}: overlapping executable labels')
        row_mode = row_layout(row, label, layout)
        if 'english_labels' in row:
            texts, widths = row['english_labels'], row['label_cells']
            if (not isinstance(texts, list) or not isinstance(widths, list)
                    or len(texts) != len(widths)
                    or any(type(width) is not int or width <= 0 for width in widths)
                    or sum(widths) != count):
                raise ValueError(f'{label}: label widths must match the native cell count')
        else:
            texts, widths = [row['english']], [count]
        tokens, position = [], 0
        for index, (text, width) in enumerate(zip(texts, widths, strict=True), 1):
            if text is None:
                tokens.extend(original[position:position + width])  # retained label
            else:
                tokens.extend(encode_line(text, width, glyphs, row_mode, paired_tokens, f'{label} label {index}'))
            position += width
        struct.pack_into(f'>{count}H', output, offset + 2, *tokens)
        occupied.update(range(offset, end))

    for row in rows:
        guarded(row, edit, paired_tokens, failures)
    return bytes(output)


DEFAULT_NAME_STRIDE = 18
DEFAULT_NAME_CELLS = 8
DEFAULT_NAME_TABLE = 462532  # 1ST.BIN of T-20115G V1.001: first of seven 18-byte records (Abel)


def replace_default_names(executable, rows, glyphs, *, failures=None):
    """Default character names of 1ST.BIN: 18-byte stride records, BE16 count + 8 cells.

    The name-entry setup (0x06053ec0 of V1.001) copies a whole 18-byte record into the player name buffer, which the
    name-entry screen edits with native glyphs and which dialogue expands through F1xx references. So these
    cells are NATIVE Latin glyph tokens (latin-glyphs.json), one letter per cell, never tile tokens; unused cells
    are the native blank 0x0020 and the count is the number of letters. rows: offset, source_sha256, english
    (1-8 letters of the native glyph set), optional original_count.
    """
    output = bytearray(executable)
    occupied = set()

    def edit(row):
        offset = row['offset']
        label = f'1ST.BIN default name {offset:#x}'
        end = offset + DEFAULT_NAME_STRIDE
        if (type(offset) is not int or offset < DEFAULT_NAME_TABLE or (offset - DEFAULT_NAME_TABLE) % DEFAULT_NAME_STRIDE
                or end > len(executable)):
            raise ValueError(f'{label}: not a record of the 18-byte default name table')
        count = struct.unpack_from('>H', executable, offset)[0]
        cells = struct.unpack_from(f'>{DEFAULT_NAME_CELLS}H', executable, offset + 2)
        if not 0 < count <= DEFAULT_NAME_CELLS or row.get('original_count', count) != count:
            raise ValueError(f'{label}: invalid original name count {count}')
        if hashlib.sha256(executable[offset:offset + 2 + 2 * count]).hexdigest() != row['source_sha256']:
            raise ValueError(f'{label}: original record hash mismatch')
        if any(token != 0x20 for token in cells[count:]) or any(token >= 2048 for token in cells[:count]):
            raise ValueError(f'{label}: unexpected cells in the name record')
        if occupied.intersection(range(offset, end)):
            raise ValueError(f'{label}: overlapping default names')
        text = row['english']
        if not isinstance(text, str) or not 0 < len(text) <= DEFAULT_NAME_CELLS:
            raise ValueError(f'{label}: a default name needs 1 to {DEFAULT_NAME_CELLS} letters')
        if PLACEHOLDER.search(text) or any(char not in glyphs or char == ' ' for char in text):
            raise ValueError(f'{label}: {text!r} has a character without a native glyph')
        tokens = [glyphs[char] for char in text]
        if any(token >= 0x800 for token in tokens):
            raise ValueError(f'{label}: name tokens must be native glyphs')
        tokens += [glyphs[' ']] * (DEFAULT_NAME_CELLS - len(tokens))
        struct.pack_into('>H', output, offset, len(text))
        struct.pack_into(f'>{DEFAULT_NAME_CELLS}H', output, offset + 2, *tokens)
        occupied.update(range(offset, end))

    for row in rows:
        guarded(row, edit, None, failures)
    return bytes(output)


def encode_cell_line(text, width, glyphs, layout, tile_tokens, label):
    """One line in exactly `width` cells, blank padded: no window wrapping, no native punctuation trick."""
    if not isinstance(text, str):
        raise ValueError(f'{label}: expected text')
    if PLACEHOLDER.search(text):
        raise ValueError(f'{label}: placeholders are not supported in fixed-cell fields')
    if layout == 'proportional':
        return encode_proportional(text, width, glyphs, tile_tokens, label)
    return encode_cells(text, width, glyphs, layout == 'paired', tile_tokens, label)


def encode_segment_row(parts, original, cells, glyphs, layout, tile_tokens, label):
    """One fixed-cell row made of segments, for rows whose native cells the game overwrites at run time.

    `parts` is a list of {"text": str, "cells": n} (text rendered on its own into exactly n cells, blank padded)
    and {"keep": "0000/0000"} (the original tokens at those cells stay byte for byte; each must be the native
    token of the listed character, so a digit placeholder cannot move or change). The cells add up to the row.
    """
    tokens = []
    for index, part in enumerate(parts, 1):
        where = f'{label} segment {index}'
        if not isinstance(part, dict) or ('keep' in part) == ('text' in part):
            raise ValueError(f'{where}: a segment is {{"text", "cells"}} or {{"keep"}}')
        if 'keep' in part:
            keep = part['keep']
            if not isinstance(keep, str) or not keep:
                raise ValueError(f'{where}: keep needs the characters of the placeholder cells')
            held = original[len(tokens):len(tokens) + len(keep)]
            if len(held) != len(keep) or any(glyphs.get(char) != token for char, token in zip(keep, held)):
                raise ValueError(f'{where}: the native cells at {len(tokens)}..{len(tokens) + len(keep) - 1} are not {keep!r}')
            tokens.extend(held)
        else:
            width = part.get('cells')
            if type(width) is not int or width <= 0:
                raise ValueError(f'{where}: text needs a positive "cells"')
            tokens.extend(encode_cell_line(part['text'], width, glyphs, layout, tile_tokens, where))
    if len(tokens) != cells:
        raise ValueError(f'{label}: segments cover {len(tokens)} cells, the row has {cells}')
    return tokens


STRIP_SLOT_CELLS = 6


def replace_fixed_strips(executable, localized, rows, glyphs, tile_tokens, *, layout='proportional', failures=None):
    """Fixed-cell label strips of 1ST.BIN that no counted record covers cleanly (the spell name strip).

    A strip is slots of `slot_cells` cells from `offset`, with no count words of its own (some count words of
    other counted records sit in blank cells of it, which is why a slot may overlap one). The whole ORIGINAL
    region is hash-checked (`source_sha256`, `slots` slots). english_slots has one entry per slot: text renders
    into that slot's cells (the same proportional 13 px slices as every label), "" blanks it, null keeps it. A
    slot being written must still hold its original cells in `localized`, so a strip row cannot silently
    overwrite an exec row, and every other slot is left untouched."""
    output = bytearray(localized)

    def edit(row):
        offset, slots, cells = row['offset'], row['slots'], row.get('slot_cells', STRIP_SLOT_CELLS)
        label = f'1ST.BIN strip {offset:#x}'
        if any(type(value) is not int or value <= 0 for value in (slots, cells)) or type(offset) is not int \
                or offset < 0 or offset % 2:
            raise ValueError(f'{label}: invalid strip geometry')
        end = offset + 2 * cells * slots
        if end > len(executable):
            raise ValueError(f'{label}: strip leaves the file')
        if hashlib.sha256(executable[offset:end]).hexdigest() != row['source_sha256']:
            raise ValueError(f'{label}: original strip hash mismatch')
        texts = row['english_slots']
        if not isinstance(texts, list) or len(texts) != slots:
            raise ValueError(f'{label}: english_slots needs exactly {slots} entries')
        mode = row_layout(row, label, layout)
        edits = []
        for slot, text in enumerate(texts):
            if text is None:
                continue
            start = offset + 2 * cells * slot
            if output[start:start + 2 * cells] != executable[start:start + 2 * cells]:
                raise ValueError(f'{label} slot {slot}: cells already modified by another row')
            original = struct.unpack_from(f'>{cells}H', executable, start)
            if any(token >= 2048 for token in original):
                raise ValueError(f'{label} slot {slot}: control token in the strip')
            edits.append((start, encode_cell_line(text, cells, glyphs, mode, tile_tokens, f'{label} slot {slot}')))
        for start, tokens in edits:
            struct.pack_into(f'>{cells}H', output, start, *tokens)

    for row in rows:
        guarded(row, edit, tile_tokens, failures)
    return bytes(output)


def replace_name_fields(archive, rows, glyphs, tile_tokens, *, layout='rows', failures=None, cells=NAME_FIELD_CELLS):
    """Fixed-width name fields: a BE16 cell count followed by `cells` cells (PARAMETA members 1, 8 and 9).

    The field is the whole count word plus 8 cells, e.g. 18 bytes at +0 of an item record or at +18 of a
    136-byte EID record. The game pads unused cells with blank 0x0020; the count is the used length. The new
    count is the larger of the original count and the English cells, so the count never shrinks (what the
    engine does with it is not traced); the other cells are written blank. rows: member, optional also_members,
    offset, source_sha256, english_lines [text] (None keeps the field).
    """
    output = bytearray(archive)
    occupied = set()
    expanded = [dict(row, member=member) for row in rows for member in (row['member'], *row.get('also_members', []))]

    def edit(row):
        index, offset = row['member'], row['offset']
        label = f'member {index} offset {offset:#x}'
        text = row['english_lines'][0] if isinstance(row.get('english_lines'), list) and len(row['english_lines']) == 1 \
            else row.get('english')
        if text is None:
            return  # retained
        start, end = read_member(archive, index)
        if offset < 0 or offset % 2 or start + offset + 2 + 2 * cells > end:
            raise ValueError(f'{label}: invalid name field offset')
        record = start + offset
        count = struct.unpack_from('>H', archive, record)[0]
        if not 0 < count <= cells:
            raise ValueError(f'{label}: invalid name count {count}')
        raw = archive[record:record + 2 + 2 * count]
        if hashlib.sha256(raw).hexdigest() != row['source_sha256']:
            raise ValueError(f'{label}: original record hash mismatch')
        original = struct.unpack_from(f'>{cells}H', archive, record + 2)
        if any(token != 0x20 for token in original[count:]):
            raise ValueError(f'{label}: the cells after the name are not blank padding')
        if occupied.intersection(range(record, record + 2 + 2 * cells)):
            raise ValueError(f'{label}: overlapping name edits')
        mode = row_layout(row, label, layout)
        if PLACEHOLDER.search(text):
            raise ValueError(f'{label}: placeholders are not supported in name fields')
        content = encode_content(text, cells, glyphs, mode, tile_tokens, label)
        if not content:
            raise ValueError(f'{label}: a name needs at least one cell')
        tokens = content + [glyphs[' ']] * (cells - len(content))
        struct.pack_into('>H', output, record, max(count, len(content)))
        struct.pack_into(f'>{cells}H', output, record + 2, *tokens)
        occupied.update(range(record, record + 2 + 2 * cells))

    for row in expanded:
        guarded(row, edit, tile_tokens, failures)
    return bytes(output)


def replace_cell_records(archive, rows, glyphs, tile_tokens, *, layout='rows', failures=None, default_member=None):
    """Counted records whose lines are laid out in fixed cells: SYSTEM.DAT member 18 and CHAR.DAT member 3.

    The record keeps its count; every line is encoded into exactly its native cell width and blank padded,
    with no window rules (neither consumer is the dialogue window). A record is one line of `count` cells
    (english_lines: [text]), or, with "row_cells", count / row_cells rows of that many cells with no F000
    between them (english_rows: one text per row; None keeps that row byte for byte, "" is a blank row).
    Rows without english text are left untranslated.
    """
    output = bytearray(archive)
    occupied = set()

    def edit(row):
        index = row.get('member', default_member)
        offset = row['offset']
        label = f'member {index} offset {offset:#x}'
        if 'english_rows' in row and 'english_lines' in row:
            raise ValueError(f'{label}: give english_rows or english_lines, not both')
        lines = row.get('english_rows') if 'english_rows' in row else row.get('english_lines')
        if lines is None:
            return  # not translated
        if not isinstance(lines, list):
            raise ValueError(f'{label}: english_rows/english_lines must be a list')
        start, end = read_member(archive, index)
        if type(offset) is not int or offset < 0 or offset % 2 or start + offset + 2 > end:
            raise ValueError(f'{label}: invalid record offset')
        record = start + offset
        count = struct.unpack_from('>H', archive, record)[0]
        limit = record + 2 + 2 * count
        if not 0 < count <= MAX_RECORD_TOKENS or limit > end:
            raise ValueError(f'{label}: invalid token count')
        raw = archive[record:limit]
        if hashlib.sha256(raw).hexdigest() != row['source_sha256']:
            raise ValueError(f'{label}: original record hash mismatch')
        if 'tokens' in row and row['tokens'] != count:
            raise ValueError(f'{label}: the row expects {row["tokens"]} tokens, the record has {count}')
        if occupied.intersection(range(record, limit)):
            raise ValueError(f'{label}: overlapping record edits')
        original = struct.unpack_from(f'>{count}H', raw, 2)
        if 0xf000 in original or any(token >= 2048 for token in original):
            raise ValueError(f'{label}: the record has control tokens')
        width = row.get('row_cells')
        if width is None:
            widths = [count]
        else:
            if type(width) is not int or width <= 0 or count % width:
                raise ValueError(f'{label}: {count} tokens are not whole rows of {width} cells')
            widths = [width] * (count // width)
        if len(lines) != len(widths):
            raise ValueError(f'{label}: expected {len(widths)} line(s), got {len(lines)}')
        mode = row_layout(row, label, layout)
        tokens, position = [], 0
        for number, (text, cells) in enumerate(zip(lines, widths), 1):
            if text is None:
                tokens.extend(original[position:position + cells])
            elif isinstance(text, list):
                tokens.extend(encode_segment_row(text, original[position:position + cells], cells, glyphs, mode,
                                                 tile_tokens, f'{label} line {number}'))
            else:
                tokens.extend(encode_cell_line(text, cells, glyphs, mode, tile_tokens, f'{label} line {number}'))
            position += cells
        if len(tokens) != count:
            raise ValueError(f'{label}: message allocation changed')
        struct.pack_into(f'>{count}H', output, record + 2, *tokens)
        occupied.update(range(record, limit))

    for row in rows:
        guarded(row, edit, tile_tokens, failures)
    return bytes(output)


# SOUND MODE track titles (title screen): not text records but 1bpp bitmaps in the font bank itself (SYSTEM.DAT
# member 5, 24 bytes per 16x12 glyph, row bit 15 = column 0). The list draws title i as the ten glyphs
# 1792 + 10 * i ... + 9 at the native 13 px column stride (columns 13..15 of each glyph stay blank), so a title is
# one 130 px strip; 25 titles fill glyphs 1792..2041. No text record uses these glyphs (japanese-font-map.json).
SOUND_TITLE_FIRST = 1792
SOUND_TITLE_CELLS = 10
SOUND_TITLE_COUNT = 25
SOUND_TITLE_END = SOUND_TITLE_FIRST + SOUND_TITLE_CELLS * SOUND_TITLE_COUNT
FONT_GLYPH_BYTES = 24


def sound_title_extent(font_start):
    """Byte extent of the sound title glyphs inside SYSTEM.DAT (font member starting at font_start)."""
    return (font_start + SOUND_TITLE_FIRST * FONT_GLYPH_BYTES, font_start + SOUND_TITLE_END * FONT_GLYPH_BYTES)


def strip_glyphs(text, cells, label):
    """Render one proportional line into `cells` 1bpp font glyphs (13 px each, columns 13..15 blank)."""
    if not isinstance(text, str) or not text.strip() or text != text.strip():
        raise ValueError(f'{label}: english must be nonempty text without outer spaces')
    width = cells * TILE_ADVANCE
    for spacing in (None, *range(len(TIGHT_SPACINGS))):
        font = proportional_font(spacing)
        if font.width(text) <= width:
            break
    else:
        raise ValueError(f'{label}: needs {proportional_font().width(text)} px but {cells} cells hold {width} px')
    image = font.render(text, width)
    out = bytearray()
    for cell in range(cells):
        for y in range(12):
            bits = 0
            for x in range(TILE_ADVANCE):
                if image.getpixel((cell * TILE_ADVANCE + x, y)):
                    bits |= 0x8000 >> x
            out += struct.pack('>H', bits)
    return bytes(out), spacing


def replace_sound_titles(system, rows, *, failures=None, notes=None):
    """SOUND MODE titles: each row redraws one title strip of the font bank (SYSTEM.DAT member 5).

    Row: member 5, offset (= first_glyph * 24, byte offset in the member), first_glyph (1792 + 10 * strip),
    cells (10), source_sha256 (of the strip's original 240 bytes) and english. Fail closed: wrong geometry,
    a hash mismatch, duplicates or text wider than 130 px reject the row and leave its bytes untouched."""
    output = bytearray(system)
    start, end = read_member(system, 5)
    done = set()

    def edit(row):
        first = row.get('first_glyph')
        label = f'sound title glyph {first}'
        if row.get('member') != 5 or row.get('file', 'SYSTEM.DAT') != 'SYSTEM.DAT':
            raise ValueError(f'{label}: sound titles live in SYSTEM.DAT member 5')
        if (type(first) is not int or not SOUND_TITLE_FIRST <= first < SOUND_TITLE_END
                or (first - SOUND_TITLE_FIRST) % SOUND_TITLE_CELLS):
            raise ValueError(f'{label}: first_glyph must start one of the {SOUND_TITLE_COUNT} title strips')
        if row.get('cells') != SOUND_TITLE_CELLS or row.get('offset') != first * FONT_GLYPH_BYTES:
            raise ValueError(f'{label}: expected cells {SOUND_TITLE_CELLS} and offset {first * FONT_GLYPH_BYTES:#x}')
        if first in done:
            raise ValueError(f'{label}: duplicate title row')
        a = start + first * FONT_GLYPH_BYTES
        b = a + SOUND_TITLE_CELLS * FONT_GLYPH_BYTES
        if b > end:
            raise ValueError(f'{label}: outside the font member')
        if hashlib.sha256(system[a:b]).hexdigest() != row.get('source_sha256'):
            raise ValueError(f'{label}: original strip hash mismatch')
        if row.get('english') is None:
            return
        data, spacing = strip_glyphs(row['english'], SOUND_TITLE_CELLS, label)
        output[a:b] = data
        done.add(first)
        if notes is not None and spacing is not None:
            notes.append(dict(sound_title=first, english=row['english'], tight_spacing=spacing))

    for row in rows:
        guarded(row, edit, None, failures)
    return bytes(output)


ITEM_RECORDS = 493
ITEM_STRIDE = 132
ITEM_FIRST = 8
ITEM_DESC_OFFSET = 30  # the name field is 18 bytes (count + 8 cells) at +0
EID_STRIDE = 136
EID_FIRST = 0x10


def check_item_member(archive):
    start, end = read_member(archive, 1)
    if (archive[start:start + 4] != b'ILD '
            or struct.unpack_from('>H', archive, start + 6)[0] != ITEM_RECORDS
            or end - start < ITEM_FIRST + ITEM_STRIDE * ITEM_RECORDS):
        raise ValueError('PARAMETA.DAT member 1 is not the 493-item ILD table')


def replace_item_rows(archive, rows, glyphs, tile_tokens, *, failures=None, **options):
    """PARAMETA member 1 items: 132-byte records from +8. +0 name (count + 8 cells), +30 description
    (a counted record of at most 50 tokens, F000 line breaks, up to the end of the record)."""
    check_item_member(archive)
    names, descriptions, bad = [], [], []
    for row in rows:
        item, field, offset = row.get('item'), row.get('field'), row.get('offset')
        base = ITEM_FIRST + ITEM_STRIDE * item if type(item) is int and 0 <= item < ITEM_RECORDS else None
        if row.get('member') != 1 or base is None or field not in ('name', 'desc'):
            bad.append((row, 'item rows need member 1, an item 0..492 and field name or desc'))
        elif offset != base + (0 if field == 'name' else ITEM_DESC_OFFSET):
            bad.append((row, f'item {item} {field} offset {offset} is not {base + (0 if field == "name" else ITEM_DESC_OFFSET)}'))
        elif field == 'name':
            names.append(row)
        else:
            descriptions.append(dict(row, max_end=base + ITEM_STRIDE, borrow=True))
    for row, error in bad:
        if failures is None:
            raise ValueError(error)
        failures.append(dict(member=row.get('member'), offset=row.get('offset'), source=row.get('_source'),
                             row=row_label(row), error=error))
    named = replace_name_fields(archive, names, glyphs, tile_tokens, failures=failures,
                                layout=options.get('layout', 'rows'))
    return replace_messages(named, descriptions, glyphs, tile_tokens, failures=failures, **options)


def replace_eid_names(archive, rows, glyphs, tile_tokens, *, failures=None, layout='rows'):
    """PARAMETA members 8 and 9 (EID tables): 136-byte records from +0x10, name field at +18 of the record."""
    good = []
    for row in rows:
        record, field = row.get('record'), row.get('field_offset')
        if (type(record) is int and type(field) is int and row.get('offset') != EID_FIRST + EID_STRIDE * record + field):
            error = f'name offset {row.get("offset")} is not 0x10 + 136 * record {record} + field {field}'
            if failures is None:
                raise ValueError(error)
            failures.append(dict(member=row.get('member'), offset=row.get('offset'), source=row.get('_source'),
                                 row=row_label(row), error=error))
        else:
            good.append(row)
    return replace_name_fields(archive, good, glyphs, tile_tokens, failures=failures, layout=layout)


EID_RECORDS = 511  # (0x11000 - 0x10) // 136 of PARAMETA members 8 and 9
EID_NAME_FIELD = 18


def _row_failure(row, error, failures):
    if failures is None:
        raise ValueError(error)
    failures.append(dict(member=row.get('member'), offset=row.get('offset'), source=row.get('_source'),
                         row=row_label(row), error=error))


def replace_unit_names(archive, rows, glyphs, tile_tokens, *, failures=None, layout='rows', reserved=()):
    """Enemy/NPC unit names of the EID tables (PARAMETA members 8 and 9, identical name fields).

    Battle setup copies whole 136-byte EID records into the unit table (V1.001 work RAM 0x06082f00.. in battle 2),
    and the Stats window header draws the name field at +18. These are the records names-m8 does not cover
    (generic units such as Guard, Inquisitor, Soldier). Every row must be member 8 with also_members [9],
    field_offset 18, offset 0x10 + 136 * record + 18, a record no other row (nor `reserved`, the --name-rows
    records) touches; the field itself is hash-checked by replace_name_fields.
    """
    good, seen = [], set(reserved)
    for row in rows:
        record = row.get('record')
        if (row.get('file', 'PARAMETA.DAT') != 'PARAMETA.DAT' or row.get('member') != 8
                or row.get('also_members') != [9]):
            _row_failure(row, 'unit names must target PARAMETA.DAT member 8 with also_members [9]', failures)
        elif type(record) is not int or not 0 <= record < EID_RECORDS or row.get('field_offset') != EID_NAME_FIELD:
            _row_failure(row, f'unit names need a record 0..{EID_RECORDS - 1} and field_offset {EID_NAME_FIELD}',
                         failures)
        elif row.get('offset') != EID_FIRST + EID_STRIDE * record + EID_NAME_FIELD:
            _row_failure(row, f'name offset {row.get("offset")} is not 0x10 + 136 * record {record} + 18', failures)
        elif record in seen:
            _row_failure(row, f'record {record} already has a name row', failures)
        else:
            seen.add(record)
            good.append(row)
    return replace_name_fields(archive, good, glyphs, tile_tokens, failures=failures, layout=layout)


def japanese_eid_names(archive, glyphs):
    """(member, record, offset) of every EID name field that still holds a native token outside the Latin set.

    Tile tokens (>= 0x0800) and the native Latin glyphs (latin-glyphs.json: Zorn, ???, ...) count as English."""
    latin = set(glyphs.values())
    left = []
    for member in (8, 9):
        start, end = read_member(archive, member)
        if archive[start:start + 4] != b'EID ' or end - start < EID_FIRST + EID_STRIDE * EID_RECORDS:
            raise ValueError(f'PARAMETA.DAT member {member} is not a 511-record EID table')
        for record in range(EID_RECORDS):
            offset = EID_FIRST + EID_STRIDE * record + EID_NAME_FIELD
            count = struct.unpack_from('>H', archive, start + offset)[0]
            if not 0 < count <= NAME_FIELD_CELLS:
                continue
            tokens = struct.unpack_from(f'>{count}H', archive, start + offset + 2)
            if any(token < FIRST_TILE_TOKEN and token not in latin for token in tokens):
                left.append((member, record, offset))
    return left


def check_tile_budget(tiles, report):
    """Fail clearly when the tile table cannot fit tokens or the 8 MiB BLOB; return stats if requested."""
    count = len(tiles)
    most = 0xf000 - FIRST_TILE_TOKEN
    size = count * TILE_BYTES
    if count > most:
        raise ValueError(f'{count} unique tiles exceed the {most} tile tokens below 0xf000')
    if size + BLOB_RESERVE > LIMIT:
        raise ValueError(f'{count} tiles need {size} bytes; the 8 MiB BLOB holds at most '
                         f'{LIMIT - BLOB_RESERVE} tile bytes after code reserve')
    if not report:
        return None
    proportional = sum(isinstance(key, bytes) for key in tiles)
    return dict(unique_tiles=count, proportional_tiles=proportional, paired_tiles=count - proportional,
                tile_bytes=size, token_limit=most)


def load_rows(paths):
    """Rows of the given JSON files; every row remembers its file name in "_source" (failure reports)."""
    rows = []
    for path in paths:
        data = json.loads(Path(path).read_text())
        if not isinstance(data, list):
            raise ValueError(f'{path}: expected a list of rows')
        rows.extend({'_source': Path(path).name, **row} for row in data)
    return rows


def expand_members(rows):
    return [dict(row, member=member) for row in rows for member in (row['member'], *row.get('also_members', []))]


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True, help='fresh output directory')
    parser.add_argument('--rows', type=Path, action='append', help='reviewed row file, repeat to merge batches')
    parser.add_argument('--exec-rows', type=Path, action='append', default=[],
                        help='reviewed fixed labels from the exact 1ST.BIN (a null entry of english_labels keeps '
                             'that label byte for byte)')
    parser.add_argument('--strip-rows', type=Path, action='append', default=[],
                        help='fixed-cell label strips of 1ST.BIN (the spell name strip): hash-checked region, '
                             'english_slots per fixed slot')
    parser.add_argument('--default-name-rows', type=Path, action='append', default=[],
                        help='default character names of the 18-byte stride table in 1ST.BIN (count + 8 NATIVE '
                             'Latin glyph cells, blank padded; never tile tokens)')
    parser.add_argument('--parameter-rows', type=Path, action='append', default=[],
                        help='reviewed fixed messages from PARAMETA.DAT member 5 or 6 (128-byte slots)')
    parser.add_argument('--item-rows', type=Path, action='append', default=[],
                        help='PARAMETA.DAT member 1 item names (count + 8 cells) and descriptions (counted, F000 lines)')
    parser.add_argument('--name-rows', type=Path, action='append', default=[],
                        help='PARAMETA.DAT member 8 (also_members [9]) EID names, 136-byte stride from +0x10')
    parser.add_argument('--unit-name-rows', type=Path, action='append', default=[],
                        help='enemy/NPC unit names of the EID tables not covered by --name-rows (member 8, '
                             'also_members [9], field +18); afterwards no EID name may keep a Japanese glyph')
    parser.add_argument('--char-rows', type=Path, action='append', default=[],
                        help='CHAR.DAT member 3 "BSD " battle strings (english_rows, one string per 16-cell row)')
    parser.add_argument('--save-rows', type=Path, action='append', default=[],
                        help='SYSTEM.DAT member 18 save screen strings (only member 18 bytes change)')
    parser.add_argument('--sound-title-rows', type=Path, action='append', default=[],
                        help='SOUND MODE track titles: 130 px bitmap strips of font glyphs 1792..2041 '
                             '(SYSTEM.DAT member 5; only those glyph bytes change)')
    parser.add_argument('--voice-subtitle-rows', type=Path, action='append', default=[],
                        help='voice-only script cues (54 index; 55; next) shown with an English message by the SD '
                             'program\'s opcode 55 hook (sd_voice_entry.c); rows: voice_index, member, offset, '
                             'next_opcode, speaker ("{f101}", a name or null), english (null skips the cue)')
    parser.add_argument('--graphics', action='store_true',
                        help='graphics replacement (translation/graphics specs, rendered at build time): SYSTEM.DAT SCR '
                             'members 27, 0, 1, 2, SCL4 sprite text in CHAR/SYSTEM/EVENT/MINIGAME.DAT and MAP.DAT SCR cards; '
                             'hash-checked, fail closed, changes limited to exactly the replaced byte ranges')
    parser.add_argument('--layout', choices=('rows', 'proportional'), default='rows',
                        help='rows:  each row\'s own pair_glyphs/layout (default); proportional: render every '
                             'line as one continuous bitmap with the Latin font advances, sliced into 13 px advances '
                             '(the native column stride; a line over 16 cells first moves a word down when wrapping, then tries a tighter '
                             'spacing; a final . ? ! is the native glyph only as the last resort). '
                             'Applies to scenario, parameter and 1ST.BIN executable label rows alike '
                             '(rows may override with "text_layout")')
    parser.add_argument('--wrap', action='store_true',
                        help='word-wrap rows that give "english" as free text into the record\'s lines')
    parser.add_argument('--reflow-lines', action='store_true',
                        help='also join and re-wrap english_lines rows (speaker and null lines stay in place)')
    parser.add_argument('--unbracket-names', action='store_true',
                        help='scenario rows: a retained (null) speaker line 【 F1xx 】 becomes the name and two blanks')
    parser.add_argument('--allow-failures', action='store_true',
                        help='skip rows that fail to encode (listed in failures.json) instead of failing the build')
    return parser.parse_args(argv)


def changed_outside(old, new, extents):
    """True if bytes differ anywhere outside the (start, end) extents."""
    if len(old) != len(new):
        return True
    position = 0
    for start, end in sorted(extents):
        if old[position:start] != new[position:start]:
            return True
        position = end
    return old[position:] != new[position:]


def run(args):
    """Build the pack; returns a summary dict (also written to build-summary.json)."""
    wrap_report, layout_notes = [], []
    options = dict(layout=args.layout, wrap=args.wrap, reflow=args.reflow_lines, report=wrap_report,
                   layout_notes=layout_notes)
    target = HERE.parent / 'research' / 'rerelease-target.json'
    row_files = args.rows or [HERE / 'first-message.json']
    rows = load_rows(row_files)
    exec_rows = load_rows(args.exec_rows)
    default_name_rows = load_rows(args.default_name_rows)
    strip_rows = load_rows(args.strip_rows)
    parameter_rows = load_rows(args.parameter_rows)
    item_rows = load_rows(args.item_rows)
    name_rows = load_rows(args.name_rows)
    unit_name_rows = load_rows(args.unit_name_rows)
    char_rows = load_rows(args.char_rows)
    save_rows = load_rows(args.save_rows)
    sound_title_rows = load_rows(args.sound_title_rows)
    voice_rows = load_rows(args.voice_subtitle_rows)
    if any(row['member'] not in (5, 6) or row.get('also_members') for row in parameter_rows):
        raise ValueError('Parameter messages must target member 5 or 6 of PARAMETA.DAT')
    if any(row['member'] not in (8, 9) or any(m not in (8, 9) for m in row.get('also_members', [])) for row in name_rows):
        raise ValueError('EID names must target members 8 and 9 of PARAMETA.DAT')
    if any(row.get('member') != 3 or row.get('file', 'CHAR.DAT') != 'CHAR.DAT' for row in char_rows):
        raise ValueError('Battle strings must target member 3 of CHAR.DAT')
    if any(row.get('member') != 18 or row.get('file', 'SYSTEM.DAT') != 'SYSTEM.DAT' for row in save_rows):
        raise ValueError('Save screen strings must target member 18 of SYSTEM.DAT')
    if not rows:
        raise ValueError('No translation rows to pack')
    mapping = json.loads((HERE / 'latin-glyphs.json').read_text())
    glyphs = mapping['glyphs']
    kinds = ('scenario', 'exec', 'strip', 'default_names', 'parameter', 'items', 'names', 'unit_names', 'char', 'save',
             'sound_titles', 'voice')
    failures = {kind: ([] if args.allow_failures else None) for kind in kinds}
    with Disc(args.image) as disc:
        if fingerprint(disc) != json.loads(target.read_text()):
            raise ValueError('Disc does not match T-20115G V1.001 target')
        files = {name: (fad, size) for name, fad, size in disc.files()}
        system = disc.file_bytes(*files['SYSTEM.DAT'])
        start, end = read_member(system, 5)
        if hashlib.sha256(system[start:end]).hexdigest() != mapping['font_sha256']:
            raise ValueError('Font hash differs from the verified glyph mapping')
        original = disc.file_bytes(*files['SCENARIO.DAT'])
        executable = (disc.file_bytes(*files['1ST.BIN'])
                      if exec_rows or default_name_rows or strip_rows or voice_rows else None)
        load_address = fingerprint(disc)['first_read']['load_address']
        parameters = (disc.file_bytes(*files['PARAMETA.DAT'])
                      if parameter_rows or item_rows or name_rows or unit_name_rows else None)
        battle = disc.file_bytes(*files['CHAR.DAT']) if char_rows or args.graphics else None
        graphics_bytes = ({name: disc.file_bytes(*files[name]) for name in ('EVENT.DAT', 'MINIGAME.DAT', 'MAP.DAT')}
                          if args.graphics else {})
    paired_tokens = {}
    translated = replace_messages(original, rows, glyphs, paired_tokens, failures=failures['scenario'],
                                  unbracket_names=args.unbracket_names, **options)
    if translated == original:
        raise ValueError('Translation produced no sector changes')
    localized_exec = (replace_executable_labels(executable, exec_rows, glyphs, paired_tokens, layout=args.layout,
                                                failures=failures['exec'])
                      if exec_rows else None)
    if strip_rows:
        localized_exec = replace_fixed_strips(executable, localized_exec or executable, strip_rows, glyphs,
                                              paired_tokens, layout=args.layout, failures=failures['strip'])
    if default_name_rows:
        localized_exec = replace_default_names(localized_exec or executable, default_name_rows, glyphs,
                                               failures=failures['default_names'])
    localized_parameters = parameters
    if parameter_rows:
        localized_parameters = replace_messages(localized_parameters, parameter_rows, glyphs, paired_tokens,
                                                record_stride=128, failures=failures['parameter'], **options)
    if item_rows:
        localized_parameters = replace_item_rows(localized_parameters, item_rows, glyphs, paired_tokens,
                                                 failures=failures['items'], **options)
    if name_rows:
        localized_parameters = replace_eid_names(localized_parameters, name_rows, glyphs, paired_tokens,
                                                 failures=failures['names'], layout=args.layout)
    if unit_name_rows:
        reserved = {row.get('record') for row in name_rows}
        localized_parameters = replace_unit_names(localized_parameters, unit_name_rows, glyphs, paired_tokens,
                                                  failures=failures['unit_names'], layout=args.layout,
                                                  reserved=reserved)
        for member, record, offset in japanese_eid_names(localized_parameters, glyphs):
            error = f'EID member {member} record {record}: the name field at +18 is still Japanese'
            if failures['unit_names'] is None:
                raise ValueError(error)
            failures['unit_names'].append(dict(member=member, offset=offset, source=None,
                                               row=f'member {member} offset {offset:#x}', error=error))
    localized_battle = None
    battle_extents = []
    if char_rows or args.graphics:
        localized_battle = battle
        battle_extents = [read_member(battle, 3)] if char_rows else []
        if char_rows:
            localized_battle = replace_cell_records(battle, char_rows, glyphs, paired_tokens, layout=args.layout,
                                                    failures=failures['char'], default_member=3)
    localized_system = None
    system_extents = []
    font_start, _ = read_member(system, 5)
    if save_rows or args.graphics or sound_title_rows:
        localized_system = system
        if sound_title_rows:
            localized_system = replace_sound_titles(system, sound_title_rows, failures=failures['sound_titles'],
                                                    notes=layout_notes)
            system_extents.append(sound_title_extent(font_start))
        if save_rows:
            localized_system = replace_cell_records(localized_system, save_rows, glyphs, paired_tokens, layout=args.layout,
                                                    failures=failures['save'], default_member=18)
            system_extents.append(read_member(system, 18))
        if args.graphics:
            localized_system, scr_extents = graphics_replace.apply_system(localized_system, read_member)
            system_extents += scr_extents
    graphics_files, graphics_report = {}, None
    if args.graphics:
        # SCL4 sprite text (CHAR/SYSTEM/EVENT/MINIGAME.DAT) and MAP.DAT SCR cards: hash-checked, same part boxes /
        # name tables / cell capacity, exactly the replaced byte ranges may change
        sprite_in = {'CHAR.DAT': localized_battle, 'SYSTEM.DAT': localized_system,
                     'EVENT.DAT': graphics_bytes['EVENT.DAT'], 'MINIGAME.DAT': graphics_bytes['MINIGAME.DAT']}
        sprite_out, sprite_extents, sprite_report = graphics_replace.sprite_text.apply_sprites(sprite_in, read_member)
        localized_battle, localized_system = sprite_out['CHAR.DAT'], sprite_out['SYSTEM.DAT']
        battle_extents += sprite_extents['CHAR.DAT']
        system_extents += sprite_extents['SYSTEM.DAT']
        localized_map, map_extents, card_report = graphics_replace.apply_map(graphics_bytes['MAP.DAT'], read_member)
        graphics_files = {name: (graphics_bytes[name], sprite_out[name], sprite_extents[name])
                          for name in ('EVENT.DAT', 'MINIGAME.DAT')}
        graphics_files['MAP.DAT'] = (graphics_bytes['MAP.DAT'], localized_map, map_extents)
        replaced = [('CHAR.DAT', battle, localized_battle, sprite_extents['CHAR.DAT']),
                    ('SYSTEM.DAT', system, localized_system, sprite_extents['SYSTEM.DAT'] + scr_extents),
                    *((name, *value) for name, value in graphics_files.items())]
        for name, original_bytes, new_bytes, extents in replaced:
            if any(new_bytes[a:b] == original_bytes[a:b] for a, b in extents):
                raise ValueError(f'{name}: a replaced graphics range was not changed')
        graphics_report = dict(sprites=sprite_report, cards=[{k: v for k, v in card.items() if k != 'image'}
                                                             for card in card_report])
    if localized_battle is not None and changed_outside(battle, localized_battle, battle_extents):
        raise ValueError('CHAR.DAT changed outside member 3 and the replaced sprite parts')
    if localized_system is not None:
        if changed_outside(system, localized_system, system_extents):
            raise ValueError('SYSTEM.DAT changed outside member 18, the sound title glyphs, the SCR members and the '
                             'replaced sprite parts')
        start, end = read_member(localized_system, 5)
        titles = slice(*sound_title_extent(start))
        font_bytes = bytearray(localized_system[start:end])
        font_bytes[titles.start - start:titles.stop - start] = system[titles]
        if hashlib.sha256(font_bytes).hexdigest() != mapping['font_sha256']:
            raise ValueError('SYSTEM.DAT font member changed outside the sound title glyphs')
    for name, (original_bytes, new_bytes, extents) in graphics_files.items():
        if changed_outside(original_bytes, new_bytes, extents):
            raise ValueError(f'{name} changed outside the replaced graphics ranges')
    voice_cues, voice_scripts = [], b''
    if voice_rows:
        voice_cues, voice_scripts = build_voice_subtitles(original, executable, load_address, voice_rows, glyphs,
                                                          paired_tokens, failures=failures['voice'], **options)
        if localized_exec is not None:
            check_voice_executable(localized_exec, load_address, 'localized 1ST.BIN')
        if not voice_cues:
            raise ValueError('--voice-subtitle-rows: no voice subtitle encoded')
    tile_report = check_tile_budget(paired_tokens, args.layout != 'rows' or args.wrap or args.reflow_lines)
    args.out.mkdir(parents=True, exist_ok=False)
    scenario = args.out / 'SCENARIO.DAT'
    scenario.write_bytes(translated)
    elf = args.out / 'sd-entry.elf'
    pack = args.out / (args.image.stem + '.lang')
    trans = [sys.executable, str(ROOT / 'tools' / 'trans')]
    sources = [HERE / 'sd_entry.c']
    if paired_tokens:
        font = args.out / 'paired-font.c'
        write_paired_font(font, paired_tokens)
        sources = [HERE / 'sd_paired_entry.c', font]
        if voice_cues:
            voice_source = args.out / 'voice-subtitles.c'
            write_voice_source(voice_source, voice_cues, voice_scripts)
            sources = [HERE / 'sd_voice_entry.c', font, voice_source]
    elif voice_cues:
        raise ValueError('voice subtitles need the paired tile table')
    subprocess.run([*trans, 'compile', *map(str, sources), '-o', str(elf)], check=True)
    replacements = ['--file', f'SCENARIO.DAT={scenario}']
    for name, data in (('1ST.BIN', localized_exec), ('PARAMETA.DAT', localized_parameters if
                       (parameter_rows or item_rows or name_rows or unit_name_rows) else None),
                       ('CHAR.DAT', localized_battle), ('SYSTEM.DAT', localized_system),
                       *((name, value[1]) for name, value in graphics_files.items())):
        if data is not None:
            path = args.out / name
            path.write_bytes(data)
            replacements.extend(('--file', f'{name}={path}'))
    # Each --file is compared with the disc sector by sector; every changed sector of every file lands in the
    # pack's FMAP (tools/executable_sdk._replacements), so no per-file handling is needed here.
    subprocess.run([*trans, 'pack', '--elf', str(elf), '--image', str(args.image),
                    '--target', str(target), *replacements,
                    '-o', str(pack)], check=True)
    if graphics_report is not None:
        sys.path.insert(0, str(HERE / 'graphics'))
        import graphics_review
        originals = {'CHAR.DAT': battle, 'SYSTEM.DAT': system, 'EVENT.DAT': graphics_bytes['EVENT.DAT'],
                     'MINIGAME.DAT': graphics_bytes['MINIGAME.DAT']}
        updated = {'CHAR.DAT': localized_battle, 'SYSTEM.DAT': localized_system,
                   'EVENT.DAT': graphics_files['EVENT.DAT'][1], 'MINIGAME.DAT': graphics_files['MINIGAME.DAT'][1]}
        graphics_review.write_review(args.out / 'graphics-review.png', originals, updated, read_member,
                                     graphics_bytes['MAP.DAT'], localized_map, system, localized_system,
                                     [spec['member'] for spec in graphics_replace.scr_specs()],
                                     [spec['member'] for spec in graphics_replace.card_specs()])
        (args.out / 'graphics-report.json').write_text(json.dumps(graphics_report, indent=1, ensure_ascii=False) + '\n')
    totals = dict(scenario=len(expand_members(rows)), exec=len(exec_rows), strip=len(strip_rows), default_names=len(default_name_rows), parameter=len(parameter_rows),
                  items=len(item_rows), names=len(expand_members(name_rows)),
                  unit_names=len(expand_members(unit_name_rows)),
                  char=sum(row.get('english_rows') is not None for row in char_rows),
                  save=sum('english_lines' in row for row in save_rows),
                  sound_titles=sum(row.get('english') is not None for row in sound_title_rows),
                  voice=sum(row.get('english') is not None for row in voice_rows))
    summary = dict(graphics=bool(args.graphics), pack=str(pack), pack_bytes=pack.stat().st_size,
                   rows={kind: dict(total=totals[kind], failed=len(failures[kind] or []),
                                    applied=totals[kind] - len(failures[kind] or [])) for kind in kinds},
                   untranslated_char_rows=sum(row.get('english_rows') is None for row in char_rows),
                   failures=[dict(kind=kind, **item) for kind in kinds for item in failures[kind] or []])
    if voice_rows:
        summary['voice_subtitles'] = dict(cues=len(voice_cues), script_bytes=len(voice_scripts),
                                          skipped_without_english=sum(row.get('english') is None for row in voice_rows),
                                          records=[{k: cue[k] for k in ('voice', 'next_opcode', 'member', 'cue_offset',
                                                                        'tokens')} for cue in voice_cues])
    if tile_report is not None:
        tile_report['wrap'] = dict(wrapped=sum(item['wrapped'] for item in wrap_report),
                                   left_to_english_lines=[item for item in wrap_report if not item['wrapped']])
        blob = json.loads((args.out / 'sd-entry.build.json').read_text())['blob_size']
        tile_report.update(blob_size=blob, blob_limit=LIMIT, blob_ok=blob <= LIMIT)
        (args.out / 'layout-report.json').write_text(json.dumps(tile_report, indent=2) + '\n')
        summary['tiles'] = tile_report
        print(f"Tiles: {tile_report['unique_tiles']} unique ({tile_report['proportional_tiles']} proportional, "
              f"{tile_report['paired_tiles']} paired), {tile_report['tile_bytes']} tile bytes; "
              f"BLOB {blob} of {LIMIT} bytes")
    if layout_notes:
        (args.out / 'layout-notes.json').write_text(json.dumps(layout_notes, indent=2) + '\n')
    summary['native_punctuation_rows'] = sum(bool(note.get('native_punctuation')) for note in layout_notes)
    summary['native_punctuation_lines'] = sum(note.get('native_punctuation_lines', 0) for note in layout_notes)
    summary['tight_spacing_rows'] = sum(bool(note.get('tight_spacing_lines')) for note in layout_notes)
    summary['tight_spacing_lines'] = sum(note.get('tight_spacing_lines', 0) for note in layout_notes)
    summary['unbracketed_name_lines'] = sum('unbracketed_name_line' in note for note in layout_notes)
    summary['ellipsis_split_rows'] = sum('ellipsis_split' in note for note in layout_notes)
    (args.out / 'build-summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    if summary['failures']:
        (args.out / 'failures.json').write_text(json.dumps(summary['failures'], indent=2) + '\n')
    print(f'Packed {summary["rows"]["scenario"]["applied"]} scenario rows, {len(exec_rows)} executable text records, '
          f'{len(parameter_rows)} parameter messages, {len(item_rows)} item fields, {len(name_rows)} EID names, {len(unit_name_rows)} unit names, '
          f'{len(char_rows)} battle strings, {len(save_rows)} save strings and {len(sound_title_rows)} sound titles '
          f'into {pack}'
          + (f' ({len(summary["failures"])} rows skipped)' if summary['failures'] else ''))
    return summary


def main(argv=None):
    return run(parse_args(argv))


if __name__ == '__main__':
    main()
