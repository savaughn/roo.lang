#!/usr/bin/env python3
"""Half-width letters for the narration captions, two per 16x16 font cell.

The game's font has only full-width glyphs, so an 18-cell caption box holds
18 English letters (about three words). Narration captions advance on a timer
that the builder divides between the wrapped pieces of each record, so short
pieces flash past. Here each cell carries two letters 8 px wide: a caption
line becomes 36 letters, there are about half as many pieces, and each is on
screen about twice as long.

A pair of full-width tokens (t1, t2) gets its own glyph, drawn from the
game's letters: each letter is cropped to its ink and, if wider than 7 px,
squeezed horizontally (columns OR-sampled, so 2 px strokes stay 1 px solid),
then centred in its 8 px half. Pairs are allocated cells counting down from
just below `―` (0xce8), in the order the builder first meets them; these
cells hold JIS level-1 kanji that the builder checks no text it emits still
uses (see build_sections.check_pair_cells). The runtime copies the glyphs
into the decoded font like the shop labels (runtime/hook.c, apply_glyphs).
"""
import wachfont

HALF_LINE = 36            # letters per caption line
TOP_CELL = 0xce8          # first cell above the range (`―`, used by English)
MAX_PAIRS = 1600          # the range never reaches below TOP_CELL - MAX_PAIRS (0x6a8)
SPACE = wachfont.char_to_code(' ')
# Hand-drawn halves where squeezing reads badly: the game's double-storey g
# turns into an 's' at 7 px, and the ellipsis loses a dot. Rows 6-15 / 8-9,
# matching the full-width glyphs' extents.
OVERRIDES = {
    'g': {6: '..####.#', 7: '.#...###', 8: '.#....##', 9: '.#....##', 10: '.#...###',
          11: '..####.#', 12: '......##', 13: '......##', 14: '##....#.', 15: '.#####..'},
    '…': {8: '.#..#..#', 9: '.#..#..#'},
}
_OVERRIDE_TOKENS = {wachfont.char_to_code(ch): rows for ch, rows in OVERRIDES.items()}


def _bits(font, glyph):
    return [[(int.from_bytes(font[glyph * 32 + 2 * r:glyph * 32 + 2 * r + 2], 'big') >> (15 - x)) & 1
             for x in range(16)] for r in range(16)]


def half_letter(font, token, width=7):
    """16 rows x 8 columns for one full-width token."""
    out = [[0] * 8 for _ in range(16)]
    if token == SPACE:
        return out
    if token in _OVERRIDE_TOKENS:
        for r, row in _OVERRIDE_TOKENS[token].items():
            out[r] = [int(c == '#') for c in row]
        return out
    m = _bits(font, token - wachfont.CODE_OFFSET)
    cols = [x for x in range(16) if any(m[r][x] for r in range(16))]
    if not cols:
        return out
    x0, x1 = min(cols), max(cols)
    w = x1 - x0 + 1
    nw = min(w, width)
    off = (8 - nw + 1) // 2
    for r in range(16):
        for x in range(w):
            if m[r][x0 + x]:
                out[r][off + x * nw // w] = 1
    return out


def pair_glyph(font, a, b):
    left, right = half_letter(font, a), half_letter(font, b)
    data = bytearray()
    for r in range(16):
        v = 0
        for bit in left[r] + right[r]:
            v = (v << 1) | bit
        data += v.to_bytes(2, 'big')
    return bytes(data)


class PairTable:
    """Allocates one font cell per distinct letter pair."""

    def __init__(self):
        self.cells = {}  # (a, b) -> glyph index

    def encode(self, text):
        tokens = wachfont.encode_text(text)
        if len(tokens) % 2:
            tokens.append(SPACE)
        out = []
        for i in range(0, len(tokens), 2):
            key = (tokens[i], tokens[i + 1])
            if key not in self.cells:
                if len(self.cells) >= MAX_PAIRS:
                    raise SystemExit('more than %d half-width letter pairs' % MAX_PAIRS)
                self.cells[key] = TOP_CELL - 1 - len(self.cells)
            out.append(self.cells[key] + wachfont.CODE_OFFSET)
        return out

    def decode(self, tokens):
        """Text of pair tokens (and plain tokens), for tests and previews."""
        by_cell = {g + wachfont.CODE_OFFSET: k for k, g in self.cells.items()}
        out = []
        for t in tokens:
            out.extend(by_cell.get(t, (t,)))
        return wachfont.decode_tokens([t for t in out if t >= 0x20])

    def first_cell(self):
        return TOP_CELL - len(self.cells)

    def block(self, font):
        """(first glyph index, glyph bytes) for the allocated range, ascending."""
        by_cell = {g: k for k, g in self.cells.items()}
        data = b''.join(pair_glyph(font, *by_cell[g]) for g in range(self.first_cell(), TOP_CELL))
        return self.first_cell(), data


def width(text):
    """Cells a line takes when written in half-width pairs."""
    return (len(wachfont.encode_text(text)) + 1) // 2
