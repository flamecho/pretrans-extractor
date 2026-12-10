"""Synthetic byte/identity refusal tests; no game resource or execution."""
import copy
import contextlib
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import extraction_records as records
import hunex_hlzs
import identify
import iso9660
import nsac
import pfs0
import probe
import raw_cd
import air_kvs_dat
import evb_rpgmaker_unpack
import hws_dpmx
import noa_unpack
import ns_extract
import pack_cmp
from _lib import csr, gss_scr3, kag_lexer, kuv_tables, lua52, lua_literal, sgb
from _lib.safeio import safe_destination, preflight_targets, write_new


class ExtractionContracts(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=os.environ.get("VN_TEST_TMPDIR"))
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def fixture(self):
        raw = b"prefix<NAME>:hello<WAIT>suffix"
        (self.root/"scene.bin").write_bytes(raw)
        native = raw[6:-6]
        return {
            "schema": records.SCHEMA,
            "source_sha256": sha256(b"synthetic resource-set identity").hexdigest(),
            "parser_id": "synthetic/1", "scope": ["dialogue"],
            "source_members": {"scene.bin": {"bytes": len(raw), "sha256": sha256(raw).hexdigest()}},
            "records": [{"id": "scene:6", "source_member": "scene.bin", "offset": 6,
                         "end": len(raw)-6, "kind": "dialogue", "raw_sha256": sha256(native).hexdigest(),
                         "raw_bytes_hex": native.hex(), "raw_text": "<NAME>:hello<WAIT>",
                         "text": "<NAME>:hello", "display_text": "甲:hello", "page_id": "p0", "click_id": "c0",
                         "tokens": [{"kind": "macro", "value": "<NAME>"},
                                    {"kind": "text", "value": ":hello"},
                                    {"kind": "control", "value": "<WAIT>"}],
                         "controls": ["<WAIT>"], "branches": [], "internal_key": "original_identity"}]
        }

    def test_handoff_preserves_native_identity_and_reading_is_projection(self):
        document = self.fixture()
        original = copy.deepcopy(document)
        self.assertEqual(records.validate(document)["records"], 1)
        self.assertEqual(records.verify_sources(document, self.root), 1)
        self.assertEqual(records.reading_bytes(document), b"\xef\xbb\xbf"+"甲:hello\n".encode())
        self.assertEqual(document, original)
        self.assertEqual(document["records"][0]["internal_key"], "original_identity")

    def test_handoff_rejects_wrong_byte_hash_or_changed_source(self):
        document = self.fixture()
        document["records"][0]["raw_sha256"] = "0"*64
        with self.assertRaises(ValueError):
            records.validate(document)
        document = self.fixture()
        (self.root/"scene.bin").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            records.verify_sources(document, self.root)

    def test_handoff_rejects_duplicate_id_or_unbound_member(self):
        document = self.fixture()
        document["records"].append(copy.deepcopy(document["records"][0]))
        with self.assertRaises(ValueError):
            records.validate(document)
        document = self.fixture()
        document["records"][0]["source_member"] = "missing.bin"
        with self.assertRaises(ValueError):
            records.validate(document)

    def test_handoff_rejects_changed_tokens_and_hidden_extent(self):
        for mutation in [lambda row: row["tokens"].reverse(),
                         lambda row: row.update(end=999),
                         lambda row: row.update(offset=True),
                         lambda row: row.pop("page_id")]:
            document = self.fixture()
            mutation(document["records"][0])
            with self.assertRaises(ValueError):
                records.validate(document)

    def test_handoff_does_not_hide_reading_newline(self):
        document = self.fixture()
        document["records"][0]["display_text"] = "first\nsecond"
        with self.assertRaises(ValueError):
            records.reading_bytes(document)

    def test_native_comparison_keeps_keys_branches_and_boundaries(self):
        before = self.fixture()
        after = copy.deepcopy(before)
        after["records"][0]["text"] = "translated text"
        self.assertEqual(records.compare_native_identity(before, after), 1)
        for key, value in (("internal_key", "changed"), ("branches", ["target"]), ("page_id", "changed")):
            after = copy.deepcopy(before)
            after["records"][0][key] = value
            with self.assertRaises(ValueError):
                records.compare_native_identity(before, after)

    def test_control_summary_must_keep_token_order(self):
        document = self.fixture()
        document["records"][0]["controls"] = []
        with self.assertRaises(ValueError):
            records.validate(document)

    def test_native_selector_unique_but_distinct_fields_and_occurrences_allowed(self):
        document = self.fixture()
        clone = copy.deepcopy(document["records"][0])
        clone["id"] = "other-id"
        document["records"].append(clone)
        with self.assertRaises(ValueError):
            records.validate(document)
        with self.assertRaises(ValueError):
            records.verify_sources(document, self.root)
        clone["field_path"] = "choice.label"
        self.assertEqual(records.validate(document)["records"], 2)
        clone["field_path"] = ""
        clone["occurrence"] = 1
        self.assertEqual(records.validate(document)["records"], 2)
        for field, value in (("field_path", []), ("occurrence", True), ("occurrence", -1)):
            clone[field] = value
            with self.assertRaises(ValueError):
                records.validate(document)
            clone["field_path"], clone["occurrence"] = "", 1

    def dual_fixture(self):
        document = self.fixture()
        original = document["records"][0]
        second = copy.deepcopy(original)
        second.update(id="scene:next-field", field_path="next", click_id="c1", display_text="後半")
        original["display_text"] = "前半"
        document["records"].append(second)
        document["reading_rows"] = [
            {"id": "segment-a", "kind": "segment", "record_ids": [original["id"]], "text": "前半"},
            {"id": "segment-b", "kind": "segment", "record_ids": [second["id"]], "text": "後半"},
            {"id": "page-a", "kind": "page", "record_ids": [original["id"], second["id"]],
             "segment_ids": ["segment-a", "segment-b"], "text": "前半後半"},
        ]
        return document

    def test_explicit_derived_click_and_page_rows_do_not_duplicate_native_records(self):
        document = self.dual_fixture()
        self.assertEqual(records.validate(document)["records"], 2)
        self.assertEqual(records.reading_bytes(document), b"\xef\xbb\xbf"+"前半\n後半\n前半後半\n".encode())
        revised = copy.deepcopy(document)
        revised["reading_rows"][2]["text"] = "読み取り用別投影"
        self.assertEqual(records.compare_native_identity(document, revised), 2)

    def test_reading_mapping_rejects_references_ids_text_and_boundary_mismatch(self):
        mutations = [
            lambda d: d["reading_rows"][0].update(id="segment-b"),
            lambda d: d["reading_rows"][0].update(record_ids=["missing"]),
            lambda d: d["reading_rows"][0].update(text="bad\nrow"),
            lambda d: d["reading_rows"][2].update(segment_ids=["segment-b", "segment-a"]),
            lambda d: d["records"][1].update(page_id="other-page"),
            lambda d: d["reading_rows"].pop(1),
        ]
        for mutation in mutations:
            document = self.dual_fixture()
            mutation(document)
            with self.assertRaises(ValueError):
                records.validate(document)

    def test_output_batch_rejects_existing_and_case_collisions_before_any_write(self):
        sentinel = self.root/"sentinel.bin"
        sentinel.write_bytes(b"keep")
        for paths in ([self.root/"new.bin", sentinel], [self.root/"A.bin", self.root/"a.bin"]):
            with self.assertRaises((ValueError, FileExistsError)):
                preflight_targets(paths)
        self.assertFalse((self.root/"new.bin").exists())
        self.assertEqual(sentinel.read_bytes(), b"keep")

    def test_batch_refuses_file_directory_prefix_conflicts_before_writing(self):
        for paths in ([self.root/"folder", self.root/"folder"/"text"],
                      [self.root/"FOLDER"/"text", self.root/"folder"]):
            with self.assertRaises(ValueError):
                preflight_targets(paths)
        self.assertFalse((self.root/"folder").exists())

    def test_output_alias_and_existing_parent_file_are_rejected(self):
        source = self.root/"source.bin"
        source.write_bytes(b"keep")
        with self.assertRaises(ValueError):
            preflight_targets([source], [source])
        with self.assertRaises(ValueError):
            preflight_targets([source/"child"])
        self.assertEqual(source.read_bytes(), b"keep")

    def test_dpmx_member_cannot_overwrite_its_source(self):
        source = self.root/"input.dat"
        data = bytearray(51)
        data[:4] = b"DPMX"
        struct.pack_into("<III", data, 4, 48, 1, 0)
        data[16:26] = b"input.dat\0"
        struct.pack_into("<IIII", data, 32, 0xffffffff, 0, 0, 3)
        data[48:] = b"abc"
        source.write_bytes(data)
        with patch("sys.argv", ["hws_dpmx.py", "extract", str(source), str(self.root)]):
            with self.assertRaises((ValueError, FileExistsError)):
                hws_dpmx.main()
        self.assertEqual(source.read_bytes(), bytes(data))

    def test_archive_writer_existing_output_refusal(self):
        sentinel = self.root/"keep.bin"
        sentinel.write_bytes(b"keep")
        source = self.root/"archive.bin"
        source.write_bytes(b"raw")
        with patch.object(air_kvs_dat, "load_kvs", return_value=[("keep.bin", 0, 3)]):
            with self.assertRaises(FileExistsError):
                air_kvs_dat.unpack_one(source, source, self.root)
        with patch.object(noa_unpack, "parse", return_value=(b"raw", [{"name": "keep.bin", "off": 0, "size": 3}])):
            with self.assertRaises(FileExistsError):
                noa_unpack.unpack(source, self.root)
        with patch.object(pack_cmp, "iter_members", return_value=iter([("keep.bin", b"new", "raw", 0)])), patch("sys.argv", ["pack_cmp.py", "extract", str(source), "-o", str(self.root)]):
            with self.assertRaises(FileExistsError):
                pack_cmp.main()
        fake = ({"category": "data", "name": "keep.bin"}, b"new")
        (self.root/"data").mkdir()
        nested = self.root/"data"/"keep.bin"
        nested.write_bytes(b"keep")
        with patch.object(evb_rpgmaker_unpack, "read_members", return_value=iter([fake])):
            with self.assertRaises(FileExistsError):
                evb_rpgmaker_unpack.unpack(source, self.root)
        self.assertEqual(sentinel.read_bytes(), b"keep")
        self.assertEqual(nested.read_bytes(), b"keep")

    def test_nscripter_reading_output_does_not_replace_existing_text(self):
        source = self.root/"nscript.dat"
        source.write_bytes('*define\n*start\n文章です。\\\n'.encode('cp932'))
        output = self.root/"keep.txt"
        output.write_bytes(b"keep")
        with patch("sys.argv", ["ns_extract.py", str(self.root), "--out-dir", str(self.root), "--out-name", "keep"]):
            with self.assertRaises(FileExistsError):
                ns_extract.main()
        self.assertEqual(output.read_bytes(), b"keep")

    def test_safe_member_rejects_windows_and_relative_escapes(self):
        for name in ("../outside", "/outside", "a/../b", "a\\..\\b", "x:y", "CON.txt", "a//b", "a. "):
            with self.subTest(name=name), self.assertRaises(ValueError):
                safe_destination(self.root, name)
        self.assertEqual(safe_destination(self.root, "scripts/scene.bin"), self.root/"scripts/scene.bin")

    def test_write_new_preserves_existing_output(self):
        path = self.root/"output"
        write_new(path, b"first")
        with self.assertRaises(FileExistsError):
            write_new(path, b"second")
        self.assertEqual(path.read_bytes(), b"first")

    def pfs_fixture(self, name=b"entry.bin\0", offset=0, size=3):
        return struct.pack("<4sIII", b"PFS0", 1, len(name), 0)+struct.pack("<QQII", offset, size, 0, 0)+name+b"abc"

    def test_pfs_directory_and_exact_extent(self):
        path = self.root/"sample.pfs"
        path.write_bytes(self.pfs_fixture())
        self.assertEqual(pfs0.entries(path), [{"name": "entry.bin", "offset": 50, "bytes": 3}])
        path.write_bytes(self.pfs_fixture(size=4))
        with self.assertRaises(ValueError):
            pfs0.entries(path)

    def test_pfs_rejects_unterminated_name_and_short_header(self):
        path = self.root/"bad.pfs"
        for payload in (b"PFS0", self.pfs_fixture(name=b"missing", size=0)):
            path.write_bytes(payload)
            with self.assertRaises(ValueError):
                pfs0.entries(path)

    def test_raw_cd_mode_byte_and_form2_refusal(self):
        mode1 = bytearray(2352)
        mode1[:12] = raw_cd.SYNC
        mode1[15] = 1
        mode1[16:2064] = b"A"*2048
        self.assertEqual(raw_cd.sector_data(mode1), b"A"*2048)
        mode2 = bytearray(2352)
        mode2[:12] = raw_cd.SYNC
        mode2[15] = 2
        mode2[24:2072] = b"B"*2048
        self.assertEqual(raw_cd.sector_data(mode2), b"B"*2048)
        mode2[18] = mode2[22] = 0x20
        with self.assertRaises(ValueError):
            raw_cd.sector_data(mode2)

    def test_raw_cd_preserves_source_and_existing_output(self):
        sector = bytearray(2352)
        sector[:12] = raw_cd.SYNC
        sector[15] = 1
        source = self.root/"data.bin"
        source.write_bytes(sector)
        output = self.root/"kept.iso"
        output.write_bytes(b"kept")
        with self.assertRaises(ValueError):
            raw_cd.convert(source, source)
        with self.assertRaises(FileExistsError):
            raw_cd.convert(source, output)
        self.assertEqual(source.read_bytes(), bytes(sector))
        self.assertEqual(output.read_bytes(), b"kept")

    def test_native_comparison_explicitly_allows_wording_and_is_not_wrap_proof(self):
        before = self.fixture()
        after = copy.deepcopy(before)
        after["records"][0]["text"] = "a different sentence"
        self.assertEqual(records.compare_native_identity(before, after), 1)
        self.assertNotEqual(before["records"][0]["text"].replace("\n", ""),
                            after["records"][0]["text"].replace("\n", ""))

    def test_hlzs_literal_stream_and_refusal(self):
        payload = b"\x07abc"
        envelope = struct.pack("<4sIII", b"HLZS", 1, len(payload), 3)+bytes(16)+payload
        self.assertEqual(hunex_hlzs.decompress(envelope), b"abc")
        for bad in (envelope[:-1], envelope+b"tail", struct.pack("<4sIII", b"HLZS", 1, 1, 3)+bytes(16)+b"\x00"):
            with self.assertRaises(ValueError):
                hunex_hlzs.decompress(bad)

    def test_csr_requires_profile_and_keeps_original_identity(self):
        payload = b"CSR1.00\0"+struct.pack("<I", 12)+b"\x06\x00\x01\x06\x01hello\0\x01\x02"
        rows, labels = csr.parse(payload, widths={(6, 0): 1, (1, 2): 0}, string_ops={(6, 1)})
        self.assertEqual(rows[0]["name_id"], 1)
        self.assertEqual(rows[1]["text"], "hello")
        self.assertEqual(labels, {})
        self.assertEqual(csr.verify_flow(rows)["name_conflicts"], 0)
        with self.assertRaises(ValueError):
            csr.parse(payload, widths={}, string_ops={(6, 1)})

    def test_lua52_header_closure_and_invalid_opcode(self):
        header = b"\x1bLua\x52\x00\x01\x04\x08\x04\x08\x00\x19\x93\r\n\x1a\n"
        proto = struct.pack("<II3B", 0, 0, 0, 0, 2)+bytes(4*4)+bytes(8)+bytes(4*3)
        parsed = lua52.parse(header+proto)
        self.assertEqual(parsed["consts"], [])
        with self.assertRaises(ValueError):
            lua52.parse(header+proto+b"tail")
        with self.assertRaises(ValueError):
            lua52.decode(63)

    def test_lua_literal_does_not_execute_calls(self):
        parsed = lua_literal.parse('values = {"a", "b", marker="c"}')
        self.assertEqual(parsed["values"].arr, ["a", "b"])
        self.assertEqual(parsed["values"].map, {"marker": "c"})
        for code in ('value = os.execute("x")', 'value = {key=1,key=2}'):
            with self.assertRaises(ValueError):
                lua_literal.parse(code)

    def test_kag_tokens_keep_source_positions_without_script_execution(self):
        path = self.root/"scene.ks"
        path.write_text(';comment\n*start\ntext[l]\n@iscript\nnot text\n@endscript\nlast\n', encoding="utf-8")
        rows = list(kag_lexer.lex(path))
        self.assertEqual([row["value"] for row in rows if row["kind"] == "text"], ["text", "last"])
        self.assertEqual(rows[0]["line"], 2)

    def test_scr3_truncation_is_reported(self):
        valid = bytes(16)+struct.pack("<HHH", 1, 6, 7)
        rows, failure = gss_scr3.disasm(valid)
        self.assertIsNone(failure)
        self.assertEqual(len(rows), 1)
        _, failure = gss_scr3.disasm(bytes(16)+struct.pack("<HHH", 1, 20, 7))
        self.assertIsNotNone(failure)
        _, failure = gss_scr3.disasm(valid+b"x")
        self.assertIsNotNone(failure)

    def test_kuv_prologue_end_and_invalid_table(self):
        header = [0]*24
        header[0] = 0xc0deabc1
        header[1] = int.from_bytes(b"KUV ", "little")
        header[3] = header[11] = header[16] = header[17] = header[18] = 100
        header[19] = 10
        data = struct.pack("<24I", *header)+bytes(4)+b"."+bytes(8)+b"-"
        pool, calls, counts = kuv_tables.parse_kuv(data)
        self.assertEqual((pool, calls), ([], []))
        self.assertEqual(counts["end"], 1)
        with self.assertRaises(ValueError):
            kuv_tables.parse_kuv(data[:-1])

    def test_nsac_index_mirror(self):
        data = bytearray(131)
        data[:4] = b"NSAC"
        struct.pack_into("<HHIII", data, 4, 2, 1, len(data), 128, 10)
        row = struct.pack("<HII", 7, 128, 3)
        data[0x26:0x30] = row
        name = b"entry\0"
        data[0x30:0x30+len(name)] = name
        data[0x30+len(name):0x30+len(name)+10] = row
        data[128:] = b"abc"
        self.assertEqual(nsac.parse(data)[0]["id"], 7)
        data[0x30+len(name)] = 8
        with self.assertRaises(ValueError):
            nsac.parse(data)

    def test_signature_and_probe_integer_offset(self):
        path = self.root/"data.bin"
        path.write_bytes(b"xxxx"+struct.pack("<II", 7, 9))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            probe.cmd_u32(path, 4, 2)
        self.assertIn("00000007 00000009", output.getvalue())
        path.write_bytes(b"CSR1.00\0")
        self.assertEqual(identify.inspect(path)["signature_candidates"][0]["format"], "CSR1.00")

    def test_iso_endian_mirrors_and_multi_extent_refusal(self):
        raw = bytearray(34)
        raw[0] = 34
        struct.pack_into("<I", raw, 2, 20)
        struct.pack_into(">I", raw, 6, 20)
        struct.pack_into("<I", raw, 10, 3)
        struct.pack_into(">I", raw, 14, 3)
        raw[32] = 1
        raw[33] = ord("A")
        self.assertEqual(iso9660.parse_record(raw)["bytes"], 3)
        raw[25] = 128
        with self.assertRaises(ValueError):
            iso9660.parse_record(raw)

    def test_sgb_reader_rejects_truncated_string(self):
        with self.assertRaises(ValueError):
            sgb.Reader(b"\x05ab").string()


if __name__ == "__main__":
    unittest.main()
