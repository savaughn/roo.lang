#!/usr/bin/env python3
"""Glyph table for Wachenröder (GS-9183 V1.005) ASCII.PAC section 0.

The font is 3,411 glyphs of 16x16 1-bpp (32 bytes each, two bytes per row, MSB
left). Message tokens are big-endian 16-bit values; a value c >= 0x20 draws
glyph (c - 0x20). Values below 0x20 are controls (see research/message-format.md).

Glyph order, read from the rendered font sheet on 2026-11-07 and checked by
decoding the original OPMES/VTKALL/TACTEVT text into readable Japanese:

  0x000-0x05d  JIS X 0208 row 1 (0x2121-0x217e) with 15 kanji in the slots of
               rarely used symbols (see SUB_ROW1)
  0x05e-0x06b  JIS row 2, first 14 cells (0x2221-0x222e), 9 substitutions
  0x06c-0x075  full-width digits, 0x076-0x08f A-Z, 0x090-0x0a9 a-z
  0x0aa-0x0fc  hiragana (JIS row 4), 0x0fd-0x152 katakana (JIS row 5)
  0x153-0xce7  JIS level-1 kanji, rows 16-47 in order (2,965 glyphs)
  0xce8-0xceb  ―  …  訛  媚
  0xcec-0xd52  blank

The 15 + 9 substitutions were read visually at 3x zoom; treat them as
probable until one appears in decoded dialogue.
"""
GLYPH_COUNT = 3411
GLYPH_BYTES = 32
CODE_OFFSET = 0x20
SUB_ROW1 = {0x62: '烙', 0x63: '爛', 0x66: '刹', 0x67: '鬱', 0x68: '琹', 0x71: '恍',
            0x72: '靡', 0x77: '憶', 0x78: '猥', 0x79: '蜘', 0x7a: '蛛', 0x7b: '逓',
            0x7c: '逼', 0x7d: '埃', 0x7e: '賛'}
SUB_ROW2 = {0x21: '唸', 0x22: '拉', 0x23: 'ß', 0x24: '璧', 0x25: '軋', 0x26: '喘',
            0x27: '酪', 0x29: '酊', 0x2e: '撰'}


def _jis(row, col):
    try:
        return bytes([(0x20 + row) | 0x80, col | 0x80]).decode('euc_jp')
    except UnicodeDecodeError:
        return None


def build_table():
    table = []
    for col in range(0x21, 0x7f):
        table.append(SUB_ROW1.get(col) or _jis(1, col))
    for col in range(0x21, 0x2f):
        table.append(SUB_ROW2.get(col) or _jis(2, col))
    assert len(table) == 0x6c
    table += [chr(ord('０') + i) for i in range(10)]
    table += [chr(ord('Ａ') + i) for i in range(26)]
    table += [chr(ord('ａ') + i) for i in range(26)]
    table += [_jis(4, col) for col in range(0x21, 0x21 + 83)]
    table += [_jis(5, col) for col in range(0x21, 0x21 + 86)]
    assert len(table) == 0x153
    for row in range(16, 48):
        for col in range(0x21, 0x7f):
            char = _jis(row, col)
            if char:
                table.append(char)
    assert len(table) == 0xce8
    table += ['―', '…', '訛', '媚']
    table += [None] * (GLYPH_COUNT - len(table))
    assert all(table[:0xcec])
    return table


TABLE = build_table()
CHAR_TO_GLYPH = {}
for _index, _char in enumerate(TABLE):
    if _char is not None and _char not in CHAR_TO_GLYPH:
        CHAR_TO_GLYPH[_char] = _index

# ASCII text -> full-width glyph for English authoring. The game has no
# half-width glyphs in this font; the English patch of 2021 used the same codes.
# There is no ASCII hyphen glyph: '-' maps to the full-width minus the fan
# patch also used (U+2212, glyph 0x3c), and an em dash to U+2015 (glyph 0xce8).
ASCII_TO_CHAR = {' ': '　', ',': '，', '.': '．', ':': '：', ';': '；', '?': '？',
                 '!': '！', "'": '’', '"': '”', '(': '（', ')': '）', '-': '－',
                 '/': '／', '~': '～', '&': '＆', '%': '％', '#': '＃', '*': '＊',
                 '+': '＋', '=': '＝', '<': '＜', '>': '＞', '[': '［', ']': '］',
                 '_': '＿', '$': '＄', '\\': '＼', '|': '｜', '@': '＠', '{': '｛', '}': '｝',
                 '-': '−', '\u2014': '―', '\u2013': '−'}
ASCII_TO_CHAR.update({chr(ord('0') + i): chr(ord('０') + i) for i in range(10)})
ASCII_TO_CHAR.update({chr(ord('A') + i): chr(ord('Ａ') + i) for i in range(26)})
ASCII_TO_CHAR.update({chr(ord('a') + i): chr(ord('ａ') + i) for i in range(26)})
OPEN_QUOTE = '“'
ELLIPSIS = '…'


def glyph_to_char(glyph):
    return TABLE[glyph] if 0 <= glyph < len(TABLE) else None


def code_to_char(code):
    """Text token -> character, or None for controls and unmapped glyphs."""
    if code < CODE_OFFSET:
        return None
    return glyph_to_char(code - CODE_OFFSET)


def char_to_code(char):
    """Unicode character -> text token. Accepts ASCII and full-width forms."""
    full = ASCII_TO_CHAR.get(char, char)
    if full == '"':
        full = '”'
    if full == '　':
        return CODE_OFFSET
    glyph = CHAR_TO_GLYPH.get(full)
    if glyph is None:
        raise KeyError('no glyph for %r' % char)
    return glyph + CODE_OFFSET


def encode_text(text, smart_quotes=True):
    """Encode a line of English or Japanese into text tokens (no controls)."""
    codes = []
    open_quote = True
    i = 0
    while i < len(text):
        char = text[i]
        if text.startswith('...', i):
            codes.append(char_to_code(ELLIPSIS))
            i += 3
            continue
        if char == '"' and smart_quotes:
            codes.append(char_to_code(OPEN_QUOTE if open_quote else '”'))
            open_quote = not open_quote
        else:
            codes.append(char_to_code(char))
        i += 1
    return codes


def decode_tokens(tokens, unknown='<%04x>'):
    """Tokens -> string; controls and unmapped values use the unknown format."""
    return ''.join(code_to_char(t) or (unknown % t) for t in tokens)


if __name__ == '__main__':
    import sys
    for arg in sys.argv[1:]:
        print(' '.join('%04x' % c for c in encode_text(arg)), '->', decode_tokens(encode_text(arg)))
