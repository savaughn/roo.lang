"""Synthetic tests for the Wachenroeder PAC/BPE codec (no disc data)."""
import random
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'games' / 'wachenroeder' / 'tools'))
import wachpac  # noqa: E402
from wachpac import PacFormatError  # noqa: E402


def rt(data, **kw):
    assert wachpac.decode_stream(wachpac.encode_stream(data, **kw)) == data


def test_random_roundtrip():
    rng = random.Random(1)
    for n in (1, 2, 3, 255, 256, 257, 5000, 20000):
        rt(rng.randbytes(n))


def test_all_byte_values_no_free_codes():
    rt(bytes(range(256)) * 8)


def test_repetitive_compresses():
    data = b'ABABABAB' * 2000 + b'hello world ' * 500
    enc = wachpac.encode_stream(data)
    assert len(enc) < len(data) // 3
    assert wachpac.decode_stream(enc) == data
    rt(b'\x00' * 100000)
    rt(b'a' * 7)


def test_large_buffer_multi_block():
    rng = random.Random(2)
    data = bytes(rng.choice(b'abcdefgh ') for _ in range(70000))
    rt(data)
    rt(data, block_size=65535)
    rt(data, store=True)
    assert len(wachpac.encode_stream(data, store=True)) < len(data) + 20


def test_empty_section():
    enc = wachpac.encode_stream(b'')
    assert enc == b'\x00\x00\x00'
    assert wachpac.decode_stream(enc) == b''
    assert wachpac.unpack(wachpac.pack([b'', b'x'])) == [b'', b'x']


def test_store_identity_block_layout():
    enc = wachpac.encode_stream(b'xyz', store=True)
    n = int.from_bytes(enc[:3], 'big')
    assert n == len(enc) - 3
    assert wachpac.decode_stream(enc) == b'xyz'
    assert enc[-5:] == b'\x00\x03xyz'


def test_hand_built_stream():
    # skip 98 identities (0xe1), entry 98 = ('a','a'); skip 128 (0xff), explicit
    # identity entry 227 (0xe3); skip 28 (0x9b) -> index 256, table done.
    table = bytes([0xE1, 0x61, 0x61, 0xFF, 0xE3, 0x9B])
    body = table + b'\x00\x03' + bytes([98, 98, 99])      # 3 symbols: b b c
    stream = len(body).to_bytes(3, 'big') + body
    assert wachpac.decode_stream(stream) == b'aaaac'
    assert wachpac._write_table(*_table({98: (97, 97)})) == table


def _table(pairs):
    left = list(range(256))
    right = [0] * 256
    for k, (a, b) in pairs.items():
        left[k], right[k] = a, b
    return left, right


def test_nested_pairs_and_two_blocks():
    left = list(range(256))
    right = [0] * 256
    left[200], right[200] = 65, 66      # AB
    left[201], right[201] = 200, 200    # ABAB
    b1 = wachpac._write_table(left, right) + struct.pack('>H', 2) + bytes([201, 67])
    b2 = wachpac._write_table(list(range(256)), [0] * 256) + struct.pack('>H', 2) + b'zz'
    body = b1 + b2
    assert wachpac.decode_stream(len(body).to_bytes(3, 'big') + body) == b'ABABCzz'


def test_table_writer_roundtrips_random_tables():
    rng = random.Random(3)
    for _ in range(200):
        left = list(range(256))
        right = [0] * 256
        for i in rng.sample(range(256), rng.choice([0, 1, 5, 60, 200, 256])):
            a = rng.randrange(i + 1) if i else 0
            if a != i:  # components below i keep the table acyclic
                left[i], right[i] = a, rng.randrange(i)
        t = wachpac._write_table(left, right)
        syms = bytes(rng.randrange(256) for _ in range(20))
        body = t + struct.pack('>H', len(syms)) + syms
        out = wachpac.decode_stream(len(body).to_bytes(3, 'big') + body)
        exp = bytearray()
        for c in syms:
            st = [c]
            while st:
                x = st.pop()
                if left[x] == x:
                    exp.append(x)
                else:
                    st += [right[x], left[x]]
        assert out == bytes(exp)


def test_pack_unpack():
    secs = [b'hello hello hello', random.Random(4).randbytes(3000), b'', b'z' * 9999]
    pac = wachpac.pack(secs)
    assert int.from_bytes(pac[:4], 'big') == 4 * len(secs)
    assert wachpac.unpack(pac) == secs
    st = wachpac.verify(pac)
    assert st['sections'] == 4 and not st['raw']


def test_padded_and_raw_sections():
    secs = [b'abcabcabc' * 20, b'raw data']
    pac = wachpac.pack(secs, raw={1}, pad_to={0: 1056})
    kinds = [k for k, _ in wachpac.unpack_ex(pac)]
    assert kinds[0] == 'padded'
    assert wachpac.unpack_ex(pac)[0][1] == secs[0]
    with pytest.raises(PacFormatError):
        wachpac.unpack(pac)
    assert wachpac.unpack(pac, strict=False)[0] == secs[0]


def test_validation_errors():
    good = wachpac.pack([b'abc', b'def'])
    with pytest.raises(PacFormatError):
        wachpac.unpack(b'')
    with pytest.raises(PacFormatError):
        wachpac.unpack(struct.pack('>I', 6) + b'\0\0')           # not multiple of 4
    with pytest.raises(PacFormatError):
        wachpac.unpack(struct.pack('>I', 0))                       # zero first offset
    with pytest.raises(PacFormatError):
        wachpac.unpack(struct.pack('>II', 8, 99))                  # offset beyond EOF
    with pytest.raises(PacFormatError):
        wachpac.unpack(struct.pack('>IIII', 16, 20, 18, 22) + b'\0' * 8)  # unsorted
    with pytest.raises(PacFormatError):
        wachpac.unpack(struct.pack('>II', 8, 4) + b'\0' * 8)       # offset inside table
    with pytest.raises(PacFormatError):
        wachpac.unpack(good[:-1])                                  # truncated stream
    with pytest.raises(PacFormatError):
        wachpac.decode_stream(b'\x00\x00')
    with pytest.raises(PacFormatError):
        wachpac.decode_stream(b'\x00\x00\x02\x00\x00')             # stream runs dry
    with pytest.raises(PacFormatError):
        wachpac.decode_stream(wachpac.encode_stream(b'abc') + b'\0')  # trailing byte, strict
    with pytest.raises(ValueError):
        wachpac.encode_stream(b'x', block_size=70000)
    # cyclic pair (1 -> 1,1 is impossible; 2 -> 3,3 and 3 -> 2,2) must not hang
    left, right = _table({2: (3, 3), 3: (2, 2)})
    body = wachpac._write_table(left, right) + b'\x00\x01\x02'
    with pytest.raises(PacFormatError):
        wachpac.decode_stream(len(body).to_bytes(3, 'big') + body)
