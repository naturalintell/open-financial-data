"""Unit tests for ofd.kit.parquet with hand-built byte strings: varints, thrift compact structs, Snappy, the RLE / bit-packed
hybrid, page and column decoding, footers. No network, no pyarrow."""

import gzip
import struct
import unittest

from ofd.kit import parquet

# ---- tiny encoders used to build fixtures -------------------------------------------------------


def varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def zigzag(n):
    return varint((n << 1) ^ (n >> 63))


def thrift_struct(fields):
    """fields: list of (field id, kind, value) in ascending id order; kind is 'i' (i32/i64), 'b' (bytes), 's' (struct) or 'l' (list of i32)."""
    out = bytearray()
    last = 0
    for fid, kind, value in fields:
        ttype = {"i": 5, "b": 8, "s": 12, "l": 9}[kind]
        delta = fid - last
        assert 0 < delta <= 15
        out.append((delta << 4) | ttype)
        last = fid
        if kind == "i":
            out += zigzag(value)
        elif kind == "b":
            out += varint(len(value)) + value
        elif kind == "s":
            out += thrift_struct(value)
        else:  # list of i32
            out.append((len(value) << 4) | 5)
            for v in value:
                out += zigzag(v)
    out.append(0)
    return bytes(out)


def snappy_literal(data):
    """A Snappy block holding ``data`` as one literal (up to 60 bytes)."""
    assert 0 < len(data) <= 60
    return varint(len(data)) + bytes([(len(data) - 1) << 2]) + data


class Varint(unittest.TestCase):
    def test_reader_varint(self):
        for n in (0, 1, 127, 128, 300, 16384, 2**32 + 5):
            self.assertEqual(parquet.ThriftReader(varint(n)).varint(), n)

    def test_known_bytes(self):
        self.assertEqual(parquet.ThriftReader(b"\xac\x02").varint(), 300)
        self.assertEqual(parquet.ThriftReader(b"\x7f").varint(), 127)

    def test_zigzag(self):
        for n in (0, -1, 1, -2, 2, 12345, -12345):
            self.assertEqual(parquet.ThriftReader(zigzag(n)).zigzag(), n)
        self.assertEqual(parquet.ThriftReader(b"\x01").zigzag(), -1)
        self.assertEqual(parquet.ThriftReader(b"\x04").zigzag(), 2)


class Thrift(unittest.TestCase):
    def test_nested_struct_list_and_bytes(self):
        data = thrift_struct([(1, "i", 7), (2, "b", b"hello"), (3, "s", [(1, "i", -3), (2, "l", [1, 2, 3])]), (5, "i", 99)])
        self.assertEqual(
            parquet.ThriftReader(data).struct(),
            {1: 7, 2: b"hello", 3: {1: -3, 2: [1, 2, 3]}, 5: 99},
        )

    def test_long_form_field_header(self):
        # field id 20 after id 1: delta 19 does not fit in a nibble, so the id is written as a zigzag varint
        data = bytes([0x15]) + zigzag(4) + bytes([0x05]) + zigzag(20) + zigzag(8) + b"\x00"
        self.assertEqual(parquet.ThriftReader(data).struct(), {1: 4, 20: 8})

    def test_booleans_and_double(self):
        data = bytes([0x11, 0x12, 0x17]) + struct.pack("<d", 1.5) + b"\x00"
        self.assertEqual(parquet.ThriftReader(data).struct(), {1: True, 2: False, 3: 1.5})

    def test_unknown_type_raises(self):
        with self.assertRaises(ValueError):
            parquet.ThriftReader(b"\x1d").struct()  # type 13


class Snappy(unittest.TestCase):
    def test_literal_only(self):
        self.assertEqual(parquet.snappy_decompress(b"\x05\x10hello"), b"hello")

    def test_empty(self):
        self.assertEqual(parquet.snappy_decompress(b"\x00"), b"")

    def test_copy_with_one_byte_offset(self):
        # literal "abc" then copy 6 bytes from 3 back: tag 0b001 | (6 - 4) << 2, offset byte 3
        self.assertEqual(parquet.snappy_decompress(b"\x09\x08abc\x09\x03"), b"abcabcabc")

    def test_overlapping_copy_repeats_the_last_byte(self):
        # literal "a" then copy 7 from offset 1 -> "aaaaaaaa"
        self.assertEqual(parquet.snappy_decompress(b"\x08\x00a\x0d\x01"), b"a" * 8)

    def test_copy_with_two_byte_offset(self):
        # literal "wxyz" then copy 4 bytes (tag 0b10 | (4 - 1) << 2) from offset 4 (little endian 04 00)
        self.assertEqual(parquet.snappy_decompress(b"\x08\x0cwxyz\x0e\x04\x00"), b"wxyzwxyz")

    def test_copy_with_four_byte_offset(self):
        # tag 0b11 | (3 - 1) << 2, offset 2 as 4 bytes
        self.assertEqual(parquet.snappy_decompress(b"\x05\x04ab" + b"\x0b\x02\x00\x00\x00"), b"ababa")

    def test_one_byte_offset_with_high_bits(self):
        literal = bytes(range(256)) * 2  # 512 bytes, written as a literal with a 2-byte length
        block = varint(512 + 4) + bytes([61 << 2]) + struct.pack("<H", 511) + literal
        # copy 4 bytes from offset 300: tag 0b01 | (4 - 4) << 2 | (300 >> 8) << 5, then the low byte
        block += bytes([0x01 | ((300 >> 8) << 5), 300 & 0xFF])
        out = parquet.snappy_decompress(block)
        self.assertEqual(out[:512], literal)
        self.assertEqual(out[512:], literal[512 - 300 : 512 - 300 + 4])

    def test_long_literal_length_in_extra_bytes(self):
        data = bytes(i % 251 for i in range(100))
        block = varint(100) + bytes([60 << 2, 99]) + data
        self.assertEqual(parquet.snappy_decompress(block), data)

    def test_length_mismatch_raises(self):
        with self.assertRaises(ValueError):
            parquet.snappy_decompress(b"\x09\x10hello")


class Hybrid(unittest.TestCase):
    def test_bit_packed_spec_example(self):
        # the Parquet spec's example: values 0..7 at bit width 3 are bytes 0x88 0xC6 0xFA, in one group (header 1 << 1 | 1)
        values, pos = parquet.decode_hybrid(b"\x03\x88\xc6\xfa", 0, 3, 8)
        self.assertEqual(values, list(range(8)))
        self.assertEqual(pos, 4)

    def test_rle_run(self):
        # 5 copies of the value 3 at bit width 4: header 5 << 1, value in one byte
        self.assertEqual(parquet.decode_hybrid(b"\x0a\x03", 0, 4, 5), ([3] * 5, 2))

    def test_rle_value_uses_ceil_bit_width_bytes(self):
        # bit width 9 -> two bytes per repeated value
        self.assertEqual(parquet.decode_hybrid(b"\x06\x2c\x01", 0, 9, 3), ([300] * 3, 3))

    def test_runs_alternate_and_count_truncates(self):
        data = b"\x04\x01" + b"\x03\x05" + b"\x06\x00"  # 2 x 1; one packed group (1,0,1,0,0,0,0,0); 3 x 0
        values, pos = parquet.decode_hybrid(data, 0, 1, 10)
        self.assertEqual(values, [1, 1, 1, 0, 1, 0, 0, 0, 0, 0])
        self.assertEqual(pos, 4)

    def test_start_offset(self):
        self.assertEqual(parquet.decode_hybrid(b"xx\x06\x07", 2, 3, 3), ([7, 7, 7], 4))

    def test_zero_bit_width(self):
        # a column that can only hold the value 0: runs carry no value bytes
        self.assertEqual(parquet.decode_hybrid(b"\x08", 0, 0, 4), ([0, 0, 0, 0], 1))
        self.assertEqual(parquet.decode_hybrid(b"\x03", 0, 0, 8), ([0] * 8, 1))

    def test_multi_group_bit_packed(self):
        # two groups at width 2: 0,1,2,3,0,1,2,3 then 3,2,1,0,3,2,1,0
        def pack(vals, bw):
            n = 0
            for i, v in enumerate(vals):
                n |= v << (i * bw)
            return n.to_bytes(bw, "little")

        a, b = [0, 1, 2, 3] * 2, [3, 2, 1, 0] * 2
        data = bytes([(2 << 1) | 1]) + pack(a, 2) + pack(b, 2)
        self.assertEqual(parquet.decode_hybrid(data, 0, 2, 16), (a + b, len(data)))


def metadata(codec=parquet.CODEC_UNCOMPRESSED, num_values=3):
    return {4: codec, 5: num_values}


def page(kind, body, header_fields, codec=parquet.CODEC_UNCOMPRESSED):
    payload = snappy_literal(body) if codec == parquet.CODEC_SNAPPY else body
    header = thrift_struct([(1, "i", kind), (2, "i", len(body)), (3, "i", len(payload)), *header_fields])
    return header + payload


def plain_strings(values):
    return b"".join(struct.pack("<I", len(v)) + v for v in values)


class ColumnChunks(unittest.TestCase):
    def optional_plain_page(self, codec=parquet.CODEC_UNCOMPRESSED):
        # three rows: "abc", null, "de"; definition levels 1,0,1 as one bit-packed group (0b101)
        levels = b"\x03\x05"
        body = struct.pack("<I", len(levels)) + levels + plain_strings([b"abc", b"de"])
        return page(parquet.PAGE_DATA, body, [(5, "s", [(1, "i", 3), (2, "i", parquet.ENC_PLAIN)])], codec)

    def test_optional_plain_strings_with_nulls(self):
        buf = self.optional_plain_page()
        out = parquet.decode_column_chunk(buf, metadata(), 1, 0, parquet.TYPE_BYTE_ARRAY)
        self.assertEqual(out, [b"abc", None, b"de"])

    def test_snappy_page(self):
        buf = self.optional_plain_page(parquet.CODEC_SNAPPY)
        out = parquet.decode_column_chunk(buf, metadata(parquet.CODEC_SNAPPY), 1, 0, parquet.TYPE_BYTE_ARRAY)
        self.assertEqual(out, [b"abc", None, b"de"])

    def test_gzip_page(self):
        body = plain_strings([b"x", b"yz"])
        payload = gzip.compress(body)
        header = thrift_struct(
            [(1, "i", 0), (2, "i", len(body)), (3, "i", len(payload)), (5, "s", [(1, "i", 2), (2, "i", parquet.ENC_PLAIN)])]
        )
        out = parquet.decode_column_chunk(header + payload, metadata(parquet.CODEC_GZIP, 2), 0, 0, parquet.TYPE_BYTE_ARRAY)
        self.assertEqual(out, [b"x", b"yz"])

    def test_required_int64_plain(self):
        body = struct.pack("<3q", 10, -20, 30)
        buf = page(parquet.PAGE_DATA, body, [(5, "s", [(1, "i", 3), (2, "i", parquet.ENC_PLAIN)])])
        self.assertEqual(parquet.decode_column_chunk(buf, metadata(), 0, 0, parquet.TYPE_INT64), [10, -20, 30])

    def test_float_and_double_types(self):
        body = struct.pack("<2f", 1.5, -2.0)
        buf = page(parquet.PAGE_DATA, body, [(5, "s", [(1, "i", 2), (2, "i", parquet.ENC_PLAIN)])])
        self.assertEqual(parquet.decode_column_chunk(buf, metadata(num_values=2), 0, 0, parquet.TYPE_FLOAT), [1.5, -2.0])
        body = struct.pack("<2d", 0.25, 1e100)
        buf = page(parquet.PAGE_DATA, body, [(5, "s", [(1, "i", 2), (2, "i", parquet.ENC_PLAIN)])])
        self.assertEqual(parquet.decode_column_chunk(buf, metadata(num_values=2), 0, 0, parquet.TYPE_DOUBLE), [0.25, 1e100])

    def test_dictionary_encoded_strings(self):
        dictionary = page(parquet.PAGE_DICTIONARY, plain_strings([b"red", b"green", b"blue"]), [(7, "s", [(1, "i", 3), (2, "i", 0)])])
        # indices 2,0,0,1 at bit width 2: a bit-packed group of 8 values padded with zeros; the data page says 4 values
        packed = 0
        for i, v in enumerate([2, 0, 0, 1, 0, 0, 0, 0]):
            packed |= v << (i * 2)
        body = bytes([2]) + b"\x03" + packed.to_bytes(2, "little")
        data = page(parquet.PAGE_DATA, body, [(5, "s", [(1, "i", 4), (2, "i", parquet.ENC_RLE_DICTIONARY)])])
        out = parquet.decode_column_chunk(dictionary + data, metadata(num_values=4), 0, 0, parquet.TYPE_BYTE_ARRAY)
        self.assertEqual(out, [b"blue", b"red", b"red", b"green"])

    def test_list_column_groups_values_by_row(self):
        # max_rep = 1, max_def = 2 (list is optional, element is optional): rows [10, 20], [], [30]
        reps = [0, 1, 0, 0]
        defs = [2, 2, 0, 2]
        body = bytearray()
        for levels, bw in ((reps, 1), (defs, 2)):
            packed = 0
            for i, v in enumerate(levels + [0] * (8 - len(levels))):
                packed |= v << (i * bw)
            run = b"\x03" + packed.to_bytes(bw, "little")
            body += struct.pack("<I", len(run)) + run
        body += struct.pack("<3i", 10, 20, 30)
        buf = page(parquet.PAGE_DATA, bytes(body), [(5, "s", [(1, "i", 4), (2, "i", parquet.ENC_PLAIN)])])
        out = parquet.decode_column_chunk(buf, metadata(num_values=4), 2, 1, parquet.TYPE_INT32)
        self.assertEqual(out, [[10, 20], [], [30]])
        self.assertEqual(parquet.first_values(out), [10, None, 30])

    def test_truncated_buffer_keeps_complete_pages(self):
        first = self.optional_plain_page()
        second = self.optional_plain_page()
        buf = first + second
        meta = metadata(num_values=6)
        full = parquet.decode_column_chunk(buf, meta, 1, 0, parquet.TYPE_BYTE_ARRAY)
        self.assertEqual(full, [b"abc", None, b"de"] * 2)
        cut = buf[: len(first) + len(second) - 5]
        self.assertEqual(parquet.decode_column_chunk(cut, meta, 1, 0, parquet.TYPE_BYTE_ARRAY, truncated=True), [b"abc", None, b"de"])
        # cut inside the second page header
        cut = buf[: len(first) + 2]
        self.assertEqual(parquet.decode_column_chunk(cut, meta, 1, 0, parquet.TYPE_BYTE_ARRAY, truncated=True), [b"abc", None, b"de"])

    def test_stops_after_num_values(self):
        buf = self.optional_plain_page() * 2
        out = parquet.decode_column_chunk(buf, metadata(num_values=3), 1, 0, parquet.TYPE_BYTE_ARRAY)
        self.assertEqual(out, [b"abc", None, b"de"])

    def test_unsupported_codec_and_encoding(self):
        buf = self.optional_plain_page()
        with self.assertRaises(ValueError):
            parquet.decode_column_chunk(buf, metadata(codec=3), 1, 0, parquet.TYPE_BYTE_ARRAY)
        bad = page(parquet.PAGE_DATA, b"\x00" * 8, [(5, "s", [(1, "i", 2), (2, "i", 4)])])  # DELTA_BINARY_PACKED
        with self.assertRaises(ValueError):
            parquet.decode_column_chunk(bad, metadata(num_values=2), 0, 0, parquet.TYPE_INT32)

    def test_first_values_on_flat_and_empty(self):
        self.assertEqual(parquet.first_values([b"a", None]), [b"a", None])
        self.assertEqual(parquet.first_values([]), [])


def schema_element(name, ptype=None, rep=None, children=None):
    e = {4: name}
    if ptype is not None:
        e[1] = ptype
    if rep is not None:
        e[3] = rep
    if children is not None:
        e[5] = children
    return e


class SchemaAndFooter(unittest.TestCase):
    def test_schema_columns_levels(self):
        md = {
            2: [
                schema_element(b"schema", children=3),
                schema_element(b"a", ptype=6, rep=1),  # optional string
                schema_element(b"b", rep=1, children=1),  # optional group ...
                schema_element(b"c", ptype=2, rep=2),  # ... holding a repeated int64
                schema_element(b"d", ptype=1, rep=0),  # required int32
            ]
        }
        self.assertEqual(
            parquet.schema_columns(md),
            {"a": (1, 0, 6), "b.c": (2, 1, 2), "d": (0, 0, 1)},
        )

    def test_chunk_metadata_and_column_path(self):
        chunk = {3: [b"b", b"c"], 4: 1}
        md = {4: [{1: [{3: chunk}, {3: {3: [b"a"]}}]}]}
        self.assertEqual(parquet.column_path(chunk), "b.c")
        self.assertEqual(sorted(parquet.chunk_metadata(md, 0)), ["a", "b.c"])

    def file_bytes(self):
        footer = thrift_struct([(1, "i", 1), (3, "i", 123456), (6, "b", b"created by tests" * 10)])
        return b"PAR1" + b"\x00" * 100 + footer + struct.pack("<I", len(footer)) + b"PAR1", footer

    def test_read_footer_in_one_read(self):
        data, _ = self.file_bytes()
        calls = []

        def get(a, b):
            calls.append((a, b))
            return data[a : b + 1]

        md = parquet.read_footer(get, len(data))
        self.assertEqual(md[3], 123456)
        self.assertEqual(calls, [(0, len(data) - 1)])

    def test_read_footer_needs_a_second_read_for_a_large_footer(self):
        data, footer = self.file_bytes()
        calls = []

        def get(a, b):
            calls.append((a, b))
            return data[a : b + 1]

        md = parquet.read_footer(get, len(data), tail_bytes=16)
        self.assertEqual(md[3], 123456)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0], (len(data) - 16, len(data) - 1))
        self.assertEqual(calls[1], (len(data) - len(footer) - 8, len(data) - 1))

    def test_read_column_over_a_fake_file(self):
        levels = b"\x03\x05"
        body = struct.pack("<I", len(levels)) + levels + plain_strings([b"abc", b"de"])
        chunk_bytes = page(parquet.PAGE_DATA, body, [(5, "s", [(1, "i", 3), (2, "i", parquet.ENC_PLAIN)])])
        data = b"PAR1" + chunk_bytes
        md = {
            2: [schema_element(b"schema", children=1), schema_element(b"text", ptype=6, rep=1)],
            4: [{1: [{3: {3: [b"text"], 4: 0, 5: 3, 7: len(chunk_bytes), 9: 4}}]}],
        }
        requests = []

        def get(a, b):
            requests.append((a, b))
            return data[a : b + 1]

        self.assertEqual(parquet.read_column(get, md, 0, "text"), [b"abc", None, b"de"])
        self.assertEqual(requests, [(4, 4 + len(chunk_bytes) - 1)])
        requests.clear()
        # a byte budget smaller than the chunk reads only that prefix and keeps what is complete
        self.assertEqual(parquet.read_column(get, md, 0, "text", max_bytes=10), [])
        self.assertEqual(requests, [(4, 13)])
        with self.assertRaises(StopIteration):
            parquet.read_column(get, md, 0, "missing")

    def test_dictionary_offset_wins_when_earlier(self):
        chunk_bytes = page(parquet.PAGE_DATA, struct.pack("<2q", 1, 2), [(5, "s", [(1, "i", 2), (2, "i", parquet.ENC_PLAIN)])])
        data = b"\x00" * 10 + chunk_bytes
        md = {
            2: [schema_element(b"schema", children=1), schema_element(b"n", ptype=2, rep=0)],
            4: [{1: [{3: {3: [b"n"], 4: 0, 5: 2, 7: len(chunk_bytes), 9: 10 + 3, 11: 10}}]}],
        }
        starts = []

        def get(a, b):
            starts.append(a)
            return data[a : b + 1]

        self.assertEqual(parquet.read_column(get, md, 0, "n"), [1, 2])
        self.assertEqual(starts, [10])


if __name__ == "__main__":
    unittest.main()
