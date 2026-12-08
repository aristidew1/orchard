"""x86sim_ld: ld64's -alias of a dylib's symbol (Debug app extensions), made the way Apple's ld64 writes it."""

import os
import shutil
import struct
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from orchard.backends import x86sim_ld as L
from orchard.backends.x86sim import X86simBackend

FOUNDATION = 3   # the dylib ordinal of the base symbol in the synthetic image


def synthetic_dylib(alias="___debug_main_executable_dylib_entry_point", base="_NSExtensionMain") -> bytes:
    """A thin arm64 MH_DYLIB as ld64.lld writes the placeholder link: the alias an absolute symbol (export trie and
    symbol table), the base an undefined symbol of dylib 3, function starts after the trie (to see the shift)."""
    trie = L.build_trie([(alias, 0x02, (0,)), ("_foo", 0, (0x1000,))])
    trie += bytes(-len(trie) % 8)
    fstarts = b"\x80\x20\x04\x00\x00\x00\x00\x00"
    names = [alias, "_foo", base]
    strtab = b" \0" + b"".join(n.encode() + b"\0" for n in names)
    strtab += bytes(-len(strtab) % 8)
    strx = [2, 2 + len(alias) + 1, 2 + len(alias) + 1 + len("_foo") + 1]
    nl = struct.pack("<IBBHQ", strx[0], L.N_ABS | L.N_EXT, 0, 0, 0)
    nl += struct.pack("<IBBHQ", strx[1], 0x0F, 1, 0, 0x1000)
    nl += struct.pack("<IBBHQ", strx[2], L.N_EXT, 0, FOUNDATION << 8, 0)
    le = 0x4000
    trie_off, fs_off = le, le + len(trie)
    sym_off = fs_off + len(fstarts)
    str_off = sym_off + len(nl)
    end = str_off + len(strtab)
    cmds = struct.pack("<II16sQQQQiiII", L.LC_SEGMENT_64, 72, b"__LINKEDIT", 0x8000, 0x4000, le, end - le, 1, 1, 0, 0)
    cmds += struct.pack("<IIII", L.LC_DYLD_EXPORTS_TRIE, 16, trie_off, len(trie))
    cmds += struct.pack("<IIII", 0x26, 16, fs_off, len(fstarts))                       # LC_FUNCTION_STARTS
    cmds += struct.pack("<IIIIII", L.LC_SYMTAB, 24, sym_off, 3, str_off, len(strtab))
    cmds += struct.pack("<II18I", L.LC_DYSYMTAB, 80, 0, 0, 0, 2, 2, 1, *([0] * 12))
    hdr = struct.pack("<IiiIIIII", L.MH_MAGIC_64, 0x0100000C, 0, 6, 5, len(cmds), 0x00100085, 0)
    head = hdr + cmds
    return head + bytes(le - len(head)) + trie + fstarts + nl + strtab


def test_trie_round_trip_with_reexports():
    entries = [("_a", 0, (0x10,)), ("_ab", 0, (0x20,)), ("_abc", L.EXPORT_SYMBOL_FLAGS_REEXPORT, (3, "_Other")),
               ("_b", 0x02, (0,)), ("___debug_main", L.EXPORT_SYMBOL_FLAGS_REEXPORT, (4, "_NSExtensionMain"))]
    assert L.parse_trie(L.build_trie(entries)) == sorted(entries)


def test_placeholder_object_defines_absolute_symbols(tmp_path):
    o = tmp_path / "a.o"
    L.placeholder_object(str(o), "arm64", ["_x", "_yy"])
    m = L.MachO(o.read_bytes())
    assert m.ftype == L.MH_OBJECT and m.cpu == 0x0100000C
    assert [(n, t) for _, _, n, _, t, _, _, _ in m.nlists()] == [("_x", L.N_ABS | L.N_EXT), ("_yy", L.N_ABS | L.N_EXT)]


def test_reexport_aliases_writes_apples_reexport_and_indirect_symbol(tmp_path):
    p = tmp_path / "X.debug.dylib"
    p.write_bytes(synthetic_dylib())
    before = L.MachO(p.read_bytes())
    fs_off0, fs_size = struct.unpack_from("<II", before.d, before.find(0x26)[0][0] + 8)
    L.reexport_aliases(str(p), [("_NSExtensionMain", "___debug_main_executable_dylib_entry_point")])
    m = L.MachO(p.read_bytes())
    _, toff, tsize = m.trie_location()
    entries = dict((n, (f, pl)) for n, f, pl in L.parse_trie(bytes(m.d[toff:toff + tsize])))
    assert entries["___debug_main_executable_dylib_entry_point"] == (L.EXPORT_SYMBOL_FLAGS_REEXPORT, (FOUNDATION, "_NSExtensionMain"))
    assert entries["_foo"] == (0, (0x1000,))
    syms = {n: (t, s, d, v) for _, _, n, _, t, s, d, v in m.nlists()}
    t, s, d, v = syms["___debug_main_executable_dylib_entry_point"]
    assert (t, s, d) == (L.N_INDR | L.N_EXT, 0, 0) and m.string(v) == "_NSExtensionMain"
    assert syms["_NSExtensionMain"][0] == L.N_EXT
    # what followed the trie moved with it, intact; __LINKEDIT grew by as much
    fs_off = struct.unpack_from("<I", m.d, m.find(0x26)[0][0] + 8)[0]
    assert fs_off - fs_off0 == tsize - (fs_off0 - toff)
    assert m.d[fs_off:fs_off + fs_size] == before.d[fs_off0:fs_off0 + fs_size]
    seg = m.find(L.LC_SEGMENT_64)[0][0]
    fileoff, filesize = struct.unpack_from("<QQ", m.d, seg + 40)
    assert fileoff + filesize == len(m.d)


def test_reexport_aliases_refuses_a_base_the_image_defines(tmp_path):
    p = tmp_path / "X.dylib"
    p.write_bytes(synthetic_dylib(base="_NSExtensionMain"))
    with pytest.raises(ValueError):
        L.reexport_aliases(str(p), [("_foo", "___debug_main_executable_dylib_entry_point")])


FAKE_LLD = """#!{py}
# ld64.lld as far as the alias goes: refuses an alias (a dylib's symbol), writes the placeholder link otherwise
import sys
sys.path[:0] = [{tests!r}, {root!r}]
from test_x86sim_ld import synthetic_dylib
args = sys.argv[1:]
open({log!r}, "a").write(" ".join(args) + "\\n")
if "-alias" in args:
    sys.stderr.write("ld64.lld: error: TODO: support aliasing to symbols of kind 3\\n")
    sys.exit(1)
assert "-u" in args and "_NSExtensionMain" in args and any(a.endswith("aliases.o") for a in args)
open(args[args.index("-o") + 1], "wb").write(synthetic_dylib())
"""


def test_main_relinks_with_a_placeholder_and_rewrites(tmp_path, monkeypatch):
    lld = tmp_path / "llvm"
    log = tmp_path / "log"
    here = Path(__file__).resolve().parent
    lld.write_text(FAKE_LLD.format(py=sys.executable, tests=str(here), root=str(here.parent), log=str(log)))
    lld.chmod(0o755)
    monkeypatch.setenv("X86SIM_LD_LLVM", str(lld))
    out = tmp_path / "X.debug.dylib"
    rc = L.main(["-arch", "arm64", "-dylib", "-alias", "_NSExtensionMain", "___debug_main_executable_dylib_entry_point",
                 "-no_adhoc_codesign", "-o", str(out)])
    assert rc == 0
    calls = log.read_text().splitlines()
    assert len(calls) == 2 and "-alias" in calls[0] and "-alias" not in calls[1]
    m = L.MachO(out.read_bytes())
    _, toff, tsize = m.trie_location()
    assert ("___debug_main_executable_dylib_entry_point", 8, (FOUNDATION, "_NSExtensionMain")) in L.parse_trie(bytes(m.d[toff:toff + tsize]))


def test_main_passes_other_errors_through(tmp_path, monkeypatch, capfd):
    lld = tmp_path / "llvm"
    lld.write_text("#!/bin/sh\necho 'ld64.lld: error: undefined symbol: _x' >&2\nexit 1\n")
    lld.chmod(0o755)
    monkeypatch.setenv("X86SIM_LD_LLVM", str(lld))
    assert L.main(["-alias", "_main", "_alt", "-o", str(tmp_path / "a")]) == 1
    assert "undefined symbol: _x" in capfd.readouterr().err


@pytest.mark.skipif(not (shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")) or os.name != "posix",
                    reason="needs a C compiler")
def test_linker_shim_keeps_argv0_and_sends_alias_links_to_the_wrapper(tmp_path, monkeypatch):
    llvm = tmp_path / "data/omarchy-apple-dev/swiftbuild/current/libexec/sweetpad/llvm"
    llvm.parent.mkdir(parents=True)
    llvm.write_text("#!/bin/sh\necho \"real $*\"\n")
    llvm.chmod(0o755)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("ORCHARD_SCRATCH", str(tmp_path / "scratch"))
    monkeypatch.delenv("SWEETPAD_LLVM", raising=False)
    shim = X86simBackend._linker_shim()
    assert shim and X86simBackend()._build_env()["SWEETPAD_LLVM"] == shim
    r = subprocess.run(["ld64.lld", "-dylib", "-o", "x"], executable=shim, capture_output=True, text=True)
    assert r.stdout.strip() == "real -dylib -o x"
    r = subprocess.run(["dsymutil", "-alias", "a", "b"], executable=shim, capture_output=True, text=True)
    assert r.stdout.strip() == "real -alias a b"           # only the linker's -alias is the wrapper's
    r = subprocess.run(["ld64.lld", "-alias", "_main", "_alt"], executable=shim, capture_output=True, text=True)
    assert r.stdout.strip() == "real -alias _main _alt"    # through x86sim_ld.py: the link succeeded as asked


def test_linker_shim_none_without_sweetpad(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.delenv("SWEETPAD_LLVM", raising=False)
    assert X86simBackend._linker_shim() is None
    assert "SWEETPAD_LLVM" not in X86simBackend()._build_env()


# -- the debug map in ld64's layout --------------------------------------------------------------------------------
def lld_debug_map_image(signature: bytes = b"") -> bytes:
    """A thin arm64 MH_DYLIB whose stabs are as ld64.lld writes them: one N_SO with the full source path, the N_OSO,
    a function's N_FUN pair without N_BNSYM / N_ENSYM, a data stab, the closing N_SO; then a local, a defined and an
    undefined symbol, an indirect symbol table (the undefined one, a local entry) and, optionally, a "signature"."""
    names = ["/src/app/main.m", "/obj/main.o", "_probe", "_DATA", "_local", "_exported", "_objc_msgSend"]
    strtab = b" \0"
    strx = {}
    for n in names:
        strx[n] = len(strtab)
        strtab += n.encode() + b"\0"
    strtab += bytes(-len(strtab) % 8)
    E = 1   # the empty string
    syms = [
        (E, L.N_SO, 1, 0, 0), (strx["/src/app/main.m"], L.N_SO, 0, 0, 0), (strx["/obj/main.o"], L.N_OSO, 0, 1, 0),
        (strx["_probe"], L.N_FUN, 1, 0, 0x4000), (E, L.N_FUN, 0, 0, 0x40), (strx["_DATA"], 0x26, 2, 0, 0x8000),
        (E, L.N_SO, 1, 0, 0),
        (strx["_local"], 0x0E, 1, 0, 0x4040), (strx["_exported"], 0x0F, 1, 0, 0x4000),
        (strx["_objc_msgSend"], L.N_EXT, 0, 1 << 8, 0),
    ]
    nl = b"".join(struct.pack("<IBBHQ", *s) for s in syms)
    indirect = struct.pack("<II", 9, 0x80000000)
    le = 0x4000
    sym_off = le
    ind_off = sym_off + len(nl)
    str_off = ind_off + len(indirect)
    sig_off = str_off + len(strtab)
    sig_off += -sig_off % 16
    end = sig_off + len(signature)
    cmds = struct.pack("<II16sQQQQiiII", L.LC_SEGMENT_64, 72, b"__LINKEDIT", 0x8000, 0x4000, le, end - le, 1, 1, 0, 0)
    cmds += struct.pack("<IIIIII", L.LC_SYMTAB, 24, sym_off, len(syms), str_off, len(strtab))
    cmds += struct.pack("<II18I", L.LC_DYSYMTAB, 80, 0, 8, 8, 1, 9, 1, 0, 0, 0, 0, 0, 0, ind_off, 2, 0, 0, 0, 0)
    n = 3
    if signature:
        cmds += struct.pack("<IIII", L.LC_CODE_SIGNATURE, 16, sig_off, len(signature))
        n += 1
    hdr = struct.pack("<IiiIIIII", L.MH_MAGIC_64, 0x0100000C, 0, 6, n, len(cmds), 0x00100085, 0)
    head = hdr + cmds
    body = head + bytes(le - len(head)) + nl + indirect + strtab
    return body + bytes(sig_off - len(body)) + signature


def test_ld64_debug_map_splits_the_source_path_and_wraps_functions():
    sig = b"SIGNATURE-BLOB-0123456789abcdef"
    m = L.MachO(L.ld64_debug_map(lld_debug_map_image(sig)))
    got = [(t, n, s, v) for _, _, n, _, t, s, _, v in m.nlists()]
    assert got[:10] == [
        (L.N_SO, "", 1, 0), (L.N_SO, "/src/app/", 0, 0), (L.N_SO, "main.m", 0, 0), (L.N_OSO, "/obj/main.o", 0, 0),
        (L.N_BNSYM, "", 1, 0x4000), (L.N_FUN, "_probe", 1, 0x4000), (L.N_FUN, "", 0, 0x40), (L.N_ENSYM, "", 1, 0x4000),
        (0x26, "_DATA", 2, 0x8000), (L.N_SO, "", 1, 0)]
    assert [n for _, _, n, *_ in m.nlists()][10:] == ["_local", "_exported", "_objc_msgSend"]
    (o,) = [c[0] for c in m.find(L.LC_DYSYMTAB)]
    f = struct.unpack_from("<18I", m.d, o + 8)
    assert f[:6] == (0, 11, 11, 1, 12, 1)                  # 3 symbols more, all stabs (local)
    ind = struct.unpack_from("<II", m.d, f[12])
    assert ind == (12, 0x80000000)                          # the undefined symbol's new index; a local entry kept
    (cs,) = [c[0] for c in m.find(L.LC_CODE_SIGNATURE)]
    off, size = struct.unpack_from("<II", m.d, cs + 8)
    assert off % 16 == 0 and m.d[off:off + size] == sig     # moved, intact, aligned
    seg = m.find(L.LC_SEGMENT_64)[0][0]
    fileoff, filesize = struct.unpack_from("<QQ", m.d, seg + 40)
    assert fileoff + filesize == len(m.d)


def test_ld64_debug_map_leaves_other_images():
    assert L.ld64_debug_map(L.ld64_debug_map(lld_debug_map_image())) is None   # already in ld64's layout
    assert L.ld64_debug_map(synthetic_dylib()) is None                         # no debug map


FAKE_PLAIN_LLD = """#!{py}
import sys
sys.path[:0] = [{tests!r}, {root!r}]
from test_x86sim_ld import lld_debug_map_image
args = sys.argv[1:]
open(args[args.index("-o") + 1], "wb").write(lld_debug_map_image())
"""


def test_main_writes_a_plain_links_debug_map_in_ld64s_layout(tmp_path, monkeypatch):
    lld = tmp_path / "llvm"
    here = Path(__file__).resolve().parent
    lld.write_text(FAKE_PLAIN_LLD.format(py=sys.executable, tests=str(here), root=str(here.parent)))
    lld.chmod(0o755)
    monkeypatch.setenv("X86SIM_LD_LLVM", str(lld))
    out = tmp_path / "App"
    assert L.main(["-arch", "arm64", "-o", str(out)]) == 0
    types = [t for _, _, _, _, t, *_ in L.MachO(out.read_bytes()).nlists()]
    assert types.count(L.N_BNSYM) == 1 and types.count(L.N_SO) == 4   # the closing one, the directory, the file, the closing one
    assert not list(tmp_path.glob(".x86sim-ld-*"))


def test_main_finds_the_output_in_a_response_file(tmp_path, monkeypatch):
    lld = tmp_path / "llvm"
    here = Path(__file__).resolve().parent
    lld.write_text(FAKE_PLAIN_LLD.format(py=sys.executable, tests=str(here), root=str(here.parent))
                   .replace('args = sys.argv[1:]', 'args = open(sys.argv[1][1:]).read().split()'))
    lld.chmod(0o755)
    monkeypatch.setenv("X86SIM_LD_LLVM", str(lld))
    out = tmp_path / "App.debug.dylib"
    rsp = tmp_path / "link.rsp"
    rsp.write_text(f"-arch arm64 -dylib -o {out}\n")
    assert L.main([f"@{rsp}"]) == 0
    assert L.N_BNSYM in [t for _, _, _, _, t, *_ in L.MachO(out.read_bytes()).nlists()]
