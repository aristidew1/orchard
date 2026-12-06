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

Usage (as a linker): X86SIM_LD_LLVM=<LLVM multi-call binary> x86sim_ld.py <ld64 arguments>
"""

from __future__ import annotations

import os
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
        os.execv(llvm, ["ld64.lld"] + argv)
    # A first link as asked: an alias of a symbol the link defines (an app's _main) is lld's own
    r = _lld(argv, stderr=subprocess.PIPE, text=True)
    if r.returncode == 0 or DYLIB_ERROR not in r.stderr:
        sys.stderr.write(r.stderr)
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
    if sign:
        # lld signs arm64 outputs ad hoc unless told not to: as the linker would have
        cs = subprocess.run(["codesign", "-s", "-", "-f", out], stderr=subprocess.PIPE, text=True)
        if cs.returncode != 0:
            sys.stderr.write(cs.stderr)
            return cs.returncode
    return 0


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
