"""ld64's `-alias` to a symbol of a dylib, for Linux builds that link with LLVM's ld64.lld (x86sim backend).

Xcode 16+ builds a Debug app extension as a stub executable plus `<Name>.debug.dylib`, and Swift Build links that
dylib with `-alias _NSExtensionMain ___debug_main_executable_dylib_entry_point`: the stub looks the entry point up in
the dylib, and for an extension it is Foundation's NSExtensionMain. ld64.lld (LLVM 23) aliases only symbols the link
defines and stops at a dylib's: "ld64.lld: error: TODO: support aliasing to symbols of kind 3" (a DylibSymbol), so no
widget, share or other app extension built on Linux.

What Apple's ld64 writes for such an alias (SwiftUI Kit's widget extension built by Xcode 26.6):
- the export trie re-exports the alias from the dylib that defines the symbol:
  `[re-export] ___debug_main_executable_dylib_entry_point (_NSExtensionMain from Foundation)`;
- the symbol table has it as an indirect symbol, `(indirect) external ___debug_main_executable_dylib_entry_point
  (for _NSExtensionMain)`, beside the undefined `_NSExtensionMain (from Foundation)`.

A link with `-alias` comes here from sweetpad's LLVM binary (see X86simBackend._linker_shim). A link whose `-alias`
base the link defines (an app's `_main`) goes through unchanged. Otherwise the link is made without those aliases,
with each alias as an absolute placeholder symbol and the base kept referenced (`-u`), and the placeholder's export
trie entry and symbol are then turned into Apple's re-export and indirect symbol.

Every link comes here, and a linked image's debug map (the stabs naming each object file, N_OSO, for the DWARF a
Debug build leaves in its .o files) is then written in ld64's layout (`ld64_debug_map`): ld64.lld gives each compile
unit one N_SO with the full source path and no N_BNSYM / N_ENSYM around a function's N_FUN pair; Apple's ld64 writes
N_SO <directory/> + N_SO <file> and wraps every function. CoreSymbolication reads the DWARF of an object file only from
ld64's layout: on Apple's iOS 26.5 runtime under x86sim, a symbolicator of an app linked by ld64.lld found the owner and
the symbol but no source line, and the same app with this layout found `main.m:126` from its .o (no dSYM).

Usage (as a linker): X86SIM_LD_LLVM=<LLVM multi-call binary> x86sim_ld.py <ld64 arguments>
"""

from __future__ import annotations

import hashlib
import os
import shlex
import struct
import subprocess
import sys
import tempfile

MH_MAGIC_64 = 0xFEEDFACF
MH_OBJECT = 1
LC_SEGMENT_64 = 0x19
LC_SYMTAB = 0x2
LC_DYSYMTAB = 0xB
LC_CODE_SIGNATURE = 0x1D
LC_DYLD_INFO = 0x22
LC_DYLD_INFO_ONLY = 0x80000022
LC_DYLD_EXPORTS_TRIE = 0x80000033
# linkedit_data_command: code signature, segment split info, function starts, data in code, dylib code sign DRs,
# linker optimization hints, exports trie, chained fixups, atom info
LINKEDIT_DATA = {0x1D, 0x1E, 0x26, 0x29, 0x2B, 0x2E, 0x80000033, 0x80000034, 0x36}
N_EXT, N_ABS, N_INDR, N_TYPE = 0x01, 0x02, 0x0A, 0x0E
N_STAB, N_FUN, N_BNSYM, N_SO, N_OSO, N_ENSYM = 0xE0, 0x24, 0x2E, 0x64, 0x66, 0x4E
EXPORT_SYMBOL_FLAGS_REEXPORT = 0x08
EXPORT_SYMBOL_FLAGS_STUB_AND_RESOLVER = 0x10
CPU = {"arm64": (0x0100000C, 0), "arm64e": (0x0100000C, 2), "x86_64": (0x01000007, 3), "arm64_32": (0x0200000C, 1)}
DYLIB_ERROR = "TODO: support aliasing to symbols of kind"


# -- export trie ---------------------------------------------------------------------------------------------------
def _uleb(b: bytes, i: int) -> tuple[int, int]:
    v = s = 0
    while True:
        c = b[i]
        i += 1
        v |= (c & 0x7F) << s
        s += 7
        if c < 0x80:
            return v, i


def _enc(v: int) -> bytes:
    out = bytearray()
    while True:
        c = v & 0x7F
        v >>= 7
        out.append(c | (0x80 if v else 0))
        if not v:
            return bytes(out)


def parse_trie(b: bytes) -> list[tuple[str, int, tuple]]:
    """[(name, flags, payload)]: payload (address,) | (ordinal, import name) | (stub, resolver)"""
    out: list[tuple[str, int, tuple]] = []
    if not b:
        return out
    stack = [(0, b"")]
    seen = set()
    while stack:
        off, prefix = stack.pop()
        if off in seen:
            raise ValueError("export trie loops")
        seen.add(off)
        size, i = _uleb(b, off)
        if size:
            end = i + size
            flags, i = _uleb(b, i)
            if flags & EXPORT_SYMBOL_FLAGS_REEXPORT:
                ordinal, i = _uleb(b, i)
                z = b.index(0, i)
                payload: tuple = (ordinal, b[i:z].decode())
            elif flags & EXPORT_SYMBOL_FLAGS_STUB_AND_RESOLVER:
                stub, i = _uleb(b, i)
                resolver, i = _uleb(b, i)
                payload = (stub, resolver)
            else:
                addr, i = _uleb(b, i)
                payload = (addr,)
            out.append((prefix.decode(), flags, payload))
            i = end
        n = b[i]
        i += 1
        for _ in range(n):
            z = b.index(0, i)
            edge = b[i:z]
            child, i = _uleb(b, z + 1)
            stack.append((child, prefix + edge))
    return sorted(out)


def _terminal(flags: int, payload: tuple) -> bytes:
    t = _enc(flags)
    if flags & EXPORT_SYMBOL_FLAGS_REEXPORT:
        t += _enc(payload[0]) + payload[1].encode() + b"\0"
    elif flags & EXPORT_SYMBOL_FLAGS_STUB_AND_RESOLVER:
        t += _enc(payload[0]) + _enc(payload[1])
    else:
        t += _enc(payload[0])
    return t


def build_trie(entries: list[tuple[str, int, tuple]]) -> bytes:
    """An export trie for these entries, laid out as ld64 and lld do (each node once, offsets fixed until stable)."""

    class Node:
        __slots__ = ("edges", "info", "offset")

        def __init__(self):
            self.edges: list[list] = []   # [label, child]
            self.info: bytes | None = None
            self.offset = 0

    root = Node()
    for name, flags, payload in sorted(entries):
        node, rest = root, name.encode()
        while True:
            for e in node.edges:
                label = e[0]
                k = 0
                while k < len(label) and k < len(rest) and label[k] == rest[k]:
                    k += 1
                if k == 0:
                    continue
                if k < len(label):              # split the edge
                    mid = Node()
                    mid.edges.append([label[k:], e[1]])
                    e[0], e[1] = label[:k], mid
                node, rest = e[1], rest[k:]
                break
            else:
                leaf = Node()
                node.edges.append([rest, leaf])
                node, rest = leaf, b""
            if not rest:
                break
        node.info = _terminal(flags, payload)
    order: list[Node] = []
    todo = [root]
    while todo:                                 # breadth-first, as ld64
        n = todo.pop(0)
        order.append(n)
        todo.extend(e[1] for e in n.edges)

    def node_bytes(n: Node) -> bytes:
        body = (_enc(len(n.info)) + n.info) if n.info is not None else b"\0"
        body += bytes([len(n.edges)])
        for label, child in n.edges:
            body += label + b"\0" + _enc(child.offset)
        return body

    while True:
        off, changed = 0, False
        for n in order:
            if n.offset != off:
                n.offset, changed = off, True
            off += len(node_bytes(n))
        if not changed:
            break
    return b"".join(node_bytes(n) for n in order)


# -- Mach-O -----------------------------------------------------------------------------------------------------------
class MachO:
    def __init__(self, data: bytes):
        self.d = bytearray(data)
        magic, self.cpu, self.sub, self.ftype, self.ncmds, self.sizeofcmds, self.flags, _ = struct.unpack_from("<IiiIIIII", self.d, 0)
        if magic != MH_MAGIC_64:
            raise ValueError("not a thin 64-bit Mach-O")
        self.cmds: list[tuple[int, int, int]] = []   # (offset, cmd, size)
        o = 32
        for _ in range(self.ncmds):
            cmd, size = struct.unpack_from("<II", self.d, o)
            self.cmds.append((o, cmd, size))
            o += size

    def find(self, *cmds: int) -> list[tuple[int, int, int]]:
        return [c for c in self.cmds if c[1] in cmds]

    def symtab(self) -> tuple[int, int, int, int, int]:
        (o, _, _), = self.find(LC_SYMTAB)
        symoff, nsyms, stroff, strsize = struct.unpack_from("<IIII", self.d, o + 8)
        return o, symoff, nsyms, stroff, strsize

    def string(self, strx: int) -> str:
        _, _, _, stroff, _ = self.symtab()
        z = self.d.index(0, stroff + strx)
        return self.d[stroff + strx:z].decode()

    def nlists(self):
        _, symoff, nsyms, _, _ = self.symtab()
        for k in range(nsyms):
            p = symoff + 16 * k
            strx, ntype, sect, desc, value = struct.unpack_from("<IBBHQ", self.d, p)
            yield k, p, self.string(strx), strx, ntype, sect, desc, value

    def trie_location(self) -> tuple[int, int, int] | None:
        """(load command field offset of dataoff, dataoff, datasize)"""
        for o, cmd, _ in self.find(LC_DYLD_EXPORTS_TRIE):
            off, size = struct.unpack_from("<II", self.d, o + 8)
            return o + 8, off, size
        for o, cmd, _ in self.find(LC_DYLD_INFO, LC_DYLD_INFO_ONLY):
            off, size = struct.unpack_from("<II", self.d, o + 40)
            return o + 40, off, size
        return None

    def shift_linkedit(self, after: int, delta: int) -> None:
        """Insert `delta` zero bytes at file offset `after` (inside __LINKEDIT) and move every offset past it."""
        self.d[after:after] = bytes(delta)

        def move(field: int) -> None:
            v, = struct.unpack_from("<I", self.d, field)
            if v >= after and v != 0:
                struct.pack_into("<I", self.d, field, v + delta)

        for o, cmd, _ in self.cmds:
            if cmd == LC_SYMTAB:
                move(o + 8)
                move(o + 16)
            elif cmd == LC_DYSYMTAB:
                for f in (32, 40, 48, 56, 64, 72):   # toc, modtab, extrefsym, indirectsym, extrel, locrel
                    move(o + f)
            elif cmd in (LC_DYLD_INFO, LC_DYLD_INFO_ONLY):
                for f in (8, 16, 24, 32, 40):        # rebase, bind, weak bind, lazy bind, export
                    move(o + f)
            elif cmd in LINKEDIT_DATA:
                move(o + 8)
            elif cmd == LC_SEGMENT_64:
                name = bytes(self.d[o + 8:o + 24]).rstrip(b"\0")
                if name == b"__LINKEDIT":
                    vmaddr, vmsize, fileoff, filesize = struct.unpack_from("<QQQQ", self.d, o + 24)
                    filesize += delta
                    page = 0x4000 if self.cpu in (0x0100000C, 0x0200000C) else 0x1000
                    vmsize = max(vmsize, (filesize + page - 1) // page * page)
                    struct.pack_into("<QQQQ", self.d, o + 24, vmaddr, vmsize, fileoff, filesize)


def reexport_aliases(path: str, aliases: list[tuple[str, str]]) -> None:
    """Turn each placeholder alias (an absolute symbol) into ld64's form: a re-export of the base symbol from the
    dylib that defines it, in the export trie and as an N_INDR symbol."""
    m = MachO(open(path, "rb").read())
    if m.find(LC_CODE_SIGNATURE):
        raise ValueError("the output is signed; link it with -no_adhoc_codesign")
    syms = {name: (k, p, strx, ntype, desc) for k, p, name, strx, ntype, _, desc, _ in m.nlists()}
    loc = m.trie_location()
    if loc is None:
        raise ValueError("the output has no export trie")
    field, toff, tsize = loc
    entries = parse_trie(bytes(m.d[toff:toff + tsize]))
    for base, alias in aliases:
        if base not in syms or alias not in syms:
            raise ValueError(f"{base} or {alias} is missing from the output's symbol table")
        _, _, bstrx, btype, bdesc = syms[base]
        ordinal = (bdesc >> 8) & 0xFF
        if btype & N_TYPE != 0 or not 0 < ordinal < 0xF0:
            raise ValueError(f"{base} is not an undefined symbol of a dylib (type {btype:#x}, ordinal {ordinal})")
        _, ap, _, atype, _ = syms[alias]
        struct.pack_into("<BBHQ", m.d, ap + 4, N_INDR | N_EXT, 0, 0, bstrx)   # n_type, n_sect, n_desc, n_value
        entries = [(n, f, p) for n, f, p in entries if n != alias] + [(alias, EXPORT_SYMBOL_FLAGS_REEXPORT, (ordinal, base))]
    trie = build_trie(entries)
    trie += bytes(-len(trie) % 8)
    if len(trie) > tsize:
        m.shift_linkedit(toff + tsize, len(trie) - tsize)
        struct.pack_into("<I", m.d, field + 4, len(trie))
    else:
        trie += bytes(tsize - len(trie))
    m.d[toff:toff + len(trie)] = trie
    tmp = path + ".alias-tmp"
    with open(tmp, "wb") as f:
        f.write(m.d)
    os.chmod(tmp, os.stat(path).st_mode)
    os.replace(tmp, path)


def ld64_debug_map(data: bytes) -> bytes | None:
    """`data` (a linked image) with its debug map in ld64's layout, or None when it has no debug map, has it in that
    layout already, or is an object file. Each compile unit's N_SO <full path> before an N_OSO becomes
    N_SO <directory/> + N_SO <file>, and each function's N_FUN pair (name and address, then its size) gets an N_BNSYM
    before and an N_ENSYM after, at its address in its section, as ld64 writes them. The stabs are the first local
    symbols: LC_DYSYMTAB's ranges and the indirect symbol table's indices move by the symbols added, the new strings go
    at the end of the string table, and what follows in __LINKEDIT (the code signature) moves. The signature is not
    recomputed: sign the result again."""
    m = MachO(data)
    if m.ftype == MH_OBJECT:
        return None
    o_sym, symoff, nsyms, stroff, strsize = m.symtab()
    old = list(struct.iter_unpack("<IBBHQ", bytes(m.d[symoff:symoff + 16 * nsyms])))
    types = {e[1] for e in old}
    if N_OSO not in types or N_BNSYM in types:
        return None
    strs = bytearray(m.d[stroff:stroff + strsize])
    empty = strs.find(b"\0", 1) if strs[:1] == b" " else strs.find(b"\0")

    def name_of(strx: int) -> str:
        return strs[strx:strs.index(b"\0", strx)].decode(errors="surrogateescape") if strx else ""

    def add_str(s: str) -> int:
        at = len(strs)
        strs.extend(s.encode(errors="surrogateescape") + b"\0")
        return at

    new, i = [], 0
    while i < len(old):
        strx, ntype, sect, desc, value = old[i]
        nxt = old[i + 1] if i + 1 < len(old) else None
        name = name_of(strx) if ntype == N_SO and nxt and nxt[1] == N_OSO else ""
        if name and "/" in name.rstrip("/") and not name.endswith("/"):
            cut = name.rindex("/") + 1
            new += [(add_str(name[:cut]), N_SO, sect, desc, value), (add_str(name[cut:]), N_SO, sect, desc, value)]
            i += 1
        elif ntype == N_FUN and sect and nxt and nxt[1] == N_FUN and nxt[2] == 0:
            new += [(empty, N_BNSYM, sect, 0, value), old[i], nxt, (empty, N_ENSYM, sect, 0, value)]
            i += 2
        else:
            new.append(old[i])
            i += 1
    added = len(new) - len(old)
    if not added:
        return None
    first_plain = next((k for k, e in enumerate(old) if not e[1] & N_STAB), len(old))
    le = [o for o, _, _ in m.find(LC_SEGMENT_64) if bytes(m.d[o + 8:o + 24]).rstrip(b"\0") == b"__LINKEDIT"]
    exact = bool(le) and struct.unpack_from("<Q", m.d, le[0] + 32)[0] == struct.unpack_from("<Q", m.d, le[0] + 48)[0]
    # the symbols: room for the added ones at the end of the table, then the whole table written again
    m.shift_linkedit(symoff + 16 * nsyms, 16 * added)
    m.d[symoff:symoff + 16 * len(new)] = b"".join(struct.pack("<IBBHQ", *e) for e in new)
    # the strings: the new ones appended (the next blob, the code signature, stays 16-byte aligned)
    _, _, _, stroff, _ = m.symtab()
    extra = bytes(strs[strsize:]) + bytes(-(len(strs) - strsize) % 16)
    m.shift_linkedit(stroff + strsize, len(extra))
    m.d[stroff + strsize:stroff + strsize + len(extra)] = extra
    struct.pack_into("<IIII", m.d, o_sym + 8, symoff, len(new), stroff, strsize + len(extra))
    for o, _, _ in m.find(LC_DYSYMTAB):
        f = list(struct.unpack_from("<18I", m.d, o + 8))
        f[1] += added                     # nlocalsym: the stabs are local symbols
        f[2] += added if f[3] else 0      # iextdefsym
        f[4] += added if f[5] else 0      # iundefsym
        struct.pack_into("<18I", m.d, o + 8, *f)
        ind, nind = f[12], f[13]
        for k in range(nind):
            v, = struct.unpack_from("<I", m.d, ind + 4 * k)
            if v < 0x40000000 and v >= first_plain:   # not INDIRECT_SYMBOL_LOCAL / _ABS
                struct.pack_into("<I", m.d, ind + 4 * k, v + added)
    if exact:   # ld64.lld's __LINKEDIT: as long in memory as in the file
        struct.pack_into("<Q", m.d, le[0] + 32, struct.unpack_from("<Q", m.d, le[0] + 48)[0])
    return bytes(m.d)


def sign_like_lld(data: bytes, identifier: str) -> bytes:
    """`data` with its code signature made again as ld64.lld makes its ad hoc "linker-signed" one (CodeSignatureSection,
    LLVM 23): a SuperBlob with one CodeDirectory, version 0x20400, flags adhoc | linker-signed, SHA-256 of each 4 KiB
    page before the signature, the executable segment (__TEXT; main binary flag for an executable), `identifier` (the
    output's file name). The signature must be the end of the file, as ld64.lld places it."""
    m = MachO(data)
    (o_cs, _, _), = m.find(LC_CODE_SIGNATURE)
    so, _ = struct.unpack_from("<II", m.d, o_cs + 8)
    text_off = text_size = 0
    for o, _, _ in m.find(LC_SEGMENT_64):
        if bytes(m.d[o + 8:o + 24]).rstrip(b"\0") == b"__TEXT":
            text_off, text_size = struct.unpack_from("<QQ", m.d, o + 40)
    page = 4096
    slots = (so + page - 1) // page
    ident = identifier.encode() + b"\0"
    blob_headers = 24                                  # SuperBlob (12) + one BlobIndex (8), aligned to 8
    all_headers = (blob_headers + 88 + len(ident) + 15) // 16 * 16
    size = all_headers + slots * 32
    cd_len = size - blob_headers
    cd = struct.pack(">IIIIIIIIIBBBBIIIIQQQQ", 0xFADE0C02, cd_len, 0x20400, 0x20002, all_headers - blob_headers, 88,
                     0, slots, so, 32, 2, 0, 12, 0, 0, 0, 0, 0, text_off, text_size, 1 if m.ftype == 2 else 0)
    cd += ident + bytes(all_headers - blob_headers - 88 - len(ident))
    cd += b"".join(hashlib.sha256(bytes(m.d[k:min(k + page, so)])).digest() for k in range(0, so, page))
    sig = struct.pack(">IIIII", 0xFADE0CC0, size, 1, 0, blob_headers) + bytes(4) + cd
    out = m.d[:so] + sig
    struct.pack_into("<I", out, o_cs + 12, size)
    for o, _, _ in m.find(LC_SEGMENT_64):
        if bytes(out[o + 8:o + 24]).rstrip(b"\0") == b"__LINKEDIT":
            vmaddr, vmsize, fileoff, filesize = struct.unpack_from("<QQQQ", out, o + 24)
            new_size = len(out) - fileoff
            # ld64.lld's __LINKEDIT is as long in memory as in the file; another layout keeps whole pages
            vmsize = new_size if vmsize == filesize else max(vmsize, (new_size + 0x3FFF) // 0x4000 * 0x4000)
            struct.pack_into("<QQQQ", out, o + 24, vmaddr, vmsize, fileoff, new_size)
    return bytes(out)


def write_ld64_debug_map(path: str) -> str | None:
    """Rewrite the image at `path` with ld64's debug map layout (ld64_debug_map), signed again as ld64.lld signs
    (sign_like_lld) when the linker had signed it. None when done or nothing to do; otherwise why the image was left
    as linked."""
    try:
        data = open(path, "rb").read()
        new = ld64_debug_map(data)
    except FileNotFoundError:
        return None
    except (OSError, ValueError, struct.error) as e:      # a fat or 32-bit image, or a truncated one: left alone
        return None if isinstance(e, ValueError) and "thin 64-bit" in str(e) else f"{e}"
    if new is None:
        return None
    if MachO(data).find(LC_CODE_SIGNATURE):
        new = sign_like_lld(new, os.path.basename(path))
    tmp = path + ".x86sim-ld"
    try:
        with open(tmp, "wb") as f:
            f.write(new)
        os.chmod(tmp, os.stat(path).st_mode)
        os.replace(tmp, path)
        return None
    except OSError as e:
        if os.path.exists(tmp):
            os.unlink(tmp)
        return f"{e}"


def placeholder_object(path: str, arch: str, names: list[str]) -> None:
    """A Mach-O object defining each name as an absolute external symbol (value 0)."""
    cpu, sub = CPU.get(arch, CPU["arm64"])
    strtab = b"\0" + b"".join(n.encode() + b"\0" for n in names)
    strtab += bytes(-len(strtab) % 8)
    symoff = 32 + 24
    nl = b""
    x = 1
    for n in names:
        nl += struct.pack("<IBBHQ", x, N_ABS | N_EXT, 0, 0, 0)
        x += len(n) + 1
    data = struct.pack("<IiiIIIII", MH_MAGIC_64, cpu, sub, MH_OBJECT, 1, 24, 0, 0)
    data += struct.pack("<IIIIII", LC_SYMTAB, 24, symoff, len(names), symoff + len(nl), len(strtab))
    with open(path, "wb") as f:
        f.write(data + nl + strtab)


# -- the linker -----------------------------------------------------------------------------------------------------
# sweetpad (Swift Build's front end) links through its LLVM multi-call binary, run as "ld64.lld"; SWEETPAD_LLVM names
# that binary for a build, and the x86sim backend points it at a small program that sends a link with -alias here
# (X86SIM_LD_LLVM: the real binary) and everything else straight to the real binary.
def _lld(args: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(["ld64.lld"] + args, executable=os.environ["X86SIM_LD_LLVM"], **kw)


def _opt(args: list[str], name: str) -> str | None:
    for i, a in enumerate(args[:-1]):
        if a == name:
            return args[i + 1]
    return None


def main(argv: list[str]) -> int:
    llvm = os.environ.get("X86SIM_LD_LLVM")
    if not llvm:
        sys.stderr.write("x86sim_ld: X86SIM_LD_LLVM (the LLVM multi-call binary to run as ld64.lld) is not set\n")
        return 2
    aliases = [(argv[i + 1], argv[i + 2]) for i, a in enumerate(argv) if a == "-alias" and i + 2 < len(argv)]
    if not aliases:
        r = _lld(argv)
        if r.returncode == 0:
            _debug_map(_opt(_expand(argv), "-o") or "a.out")
        return r.returncode
    # A first link as asked: an alias of a symbol the link defines (an app's _main) is lld's own
    r = _lld(argv, stderr=subprocess.PIPE, text=True)
    if r.returncode == 0 or DYLIB_ERROR not in r.stderr:
        sys.stderr.write(r.stderr)
        if r.returncode == 0:
            _debug_map(_opt(_expand(argv), "-o") or "a.out")
        return r.returncode
    out = _opt(argv, "-o")
    arch = _opt(argv, "-arch") or "arm64"
    with tempfile.TemporaryDirectory(prefix="x86sim-ld-") as d:
        # Which aliases name a dylib's symbol: the one alias, or each alias alone in a test link
        dylib = aliases if len(aliases) == 1 else []
        for base, alias in aliases if len(aliases) > 1 else []:
            probe = _lld(_strip_aliases(argv, [p for p in aliases if p != (base, alias)]) + ["-o", os.path.join(d, "probe")],
                         stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True)
            if DYLIB_ERROR in probe.stderr:
                dylib.append((base, alias))
        obj = os.path.join(d, "aliases.o")
        placeholder_object(obj, arch, [a for _, a in dylib])
        args = _strip_aliases(argv, dylib) + [obj]
        for base, _ in dylib:
            args += ["-u", base]
        # (the output changes after the link: a signature lld made would no longer match it)
        sign = "-no_adhoc_codesign" not in args
        if sign:
            args.append("-no_adhoc_codesign")
        r = _lld(args, stderr=subprocess.PIPE, text=True)
        sys.stderr.write(r.stderr)
        if r.returncode != 0:
            return r.returncode
    try:
        reexport_aliases(out, dylib)
    except (OSError, ValueError) as e:
        sys.stderr.write(f"ld64.lld (x86sim alias): {out}: {e}\n")
        return 1
    _debug_map(out)   # unsigned here: signed below
    if sign:
        # lld signs arm64 outputs ad hoc unless told not to: as the linker would have
        cs = subprocess.run(["codesign", "-s", "-", "-f", out], stderr=subprocess.PIPE, text=True)
        if cs.returncode != 0:
            sys.stderr.write(cs.stderr)
            return cs.returncode
    return 0


def _expand(argv: list[str], depth: int = 0) -> list[str]:
    """The arguments with each @response file read in (sweetpad hands the linker one)."""
    out = []
    for a in argv:
        if a.startswith("@") and depth < 4 and os.path.isfile(a[1:]):
            with open(a[1:]) as f:
                out += _expand(shlex.split(f.read()), depth + 1)
        else:
            out.append(a)
    return out


def _debug_map(out: str) -> None:
    why = write_ld64_debug_map(out)
    if why:   # the link stands; only CoreSymbolication's source lines are missing then
        sys.stderr.write(f"ld64.lld (x86sim): {out}: debug map left in ld64.lld's layout: {why}\n")


def _strip_aliases(argv: list[str], drop: list[tuple[str, str]]) -> list[str]:
    out, i = [], 0
    while i < len(argv):
        if argv[i] == "-alias" and i + 2 < len(argv) and (argv[i + 1], argv[i + 2]) in drop:
            i += 3
            continue
        out.append(argv[i])
        i += 1
    return out


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
