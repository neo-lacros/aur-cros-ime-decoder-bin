#!/usr/bin/env python3
"""Patch ChromeOS DT_RELR ELF64 shared libraries (e.g. libimedecoder.so)
to include the GLIBC_ABI_DT_RELR Vernaux entry required by Arch Linux glibc."""

import struct
import sys


def elf_hash(name: bytes) -> int:
    h = 0
    for b in name:
        h = ((h << 4) + b) & 0xFFFFFFFF
        g = h & 0xF0000000
        if g:
            h ^= g >> 24
        h &= ~g & 0xFFFFFFFF
    return h


def patch_dt_relr_verneed(src_path: str, dst_path: str) -> None:
    with open(src_path, "rb") as f:
        data = bytearray(f.read())

    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        raise RuntimeError(f"{src_path}: not a 64-bit little-endian ELF binary")

    if b"GLIBC_ABI_DT_RELR\x00" in data:
        with open(dst_path, "wb") as f:
            f.write(data)
        return

    (
        e_shoff,
        _e_flags,
        _e_ehsize,
        _e_phentsize,
        _e_phnum,
        e_shentsize,
        e_shnum,
        e_shstrndx,
    ) = struct.unpack_from("<QIHHHHHH", data, 0x28)

    shstr_off, shstr_sz = struct.unpack_from(
        "<QQ", data, e_shoff + e_shstrndx * e_shentsize + 0x18
    )
    shstrtab = bytes(data[shstr_off : shstr_off + shstr_sz])

    sections = {}
    for i in range(e_shnum):
        sh_pos = e_shoff + i * e_shentsize
        (
            sh_name,
            sh_type,
            sh_flags,
            sh_addr,
            sh_offset,
            sh_size,
            sh_link,
            sh_info,
            sh_addralign,
            sh_entsize,
        ) = struct.unpack_from("<IIQQQQIIQQ", data, sh_pos)
        end = shstrtab.find(b"\x00", sh_name)
        name = shstrtab[sh_name:end].decode("ascii", "replace")
        sections[name] = (sh_pos, sh_addr, sh_offset, sh_size)

    for req in (".gnu.version_r", ".dynstr", ".dynamic"):
        if req not in sections:
            raise RuntimeError(f"{src_path}: missing required ELF section {req}")

    vn_sh_pos, vn_addr, vn_off, vn_sz = sections[".gnu.version_r"]
    _, dynstr_addr, dynstr_off, _ = sections[".dynstr"]
    _, _, dynamic_off, dynamic_sz = sections[".dynamic"]

    # Locate a safe cave in LOAD #1 after .dynstr (prefer flags_help_cold)
    if "flags_help_cold" in sections:
        _, cave_addr, cave_off, cave_sz = sections["flags_help_cold"]
    else:
        raise RuntimeError(f"{src_path}: missing flags_help_cold section cave")

    needed = 32 + vn_sz + 16
    if cave_sz < needed or cave_addr <= dynstr_addr:
        raise RuntimeError(f"{src_path}: insufficient cave space ({cave_sz} < {needed})")

    relr_str = b"GLIBC_ABI_DT_RELR\x00"
    data[cave_off : cave_off + len(relr_str)] = relr_str
    relr_str_vna_name = cave_addr - dynstr_addr

    new_vn_off = cave_off + 32
    new_vn_addr = cave_addr + 32
    vn_bytes = bytearray(data[vn_off : vn_off + vn_sz])

    # Walk Verneed entries to find libc.so.6
    pos = 0
    found_libc = False
    while True:
        vn_ver, vn_cnt, vn_file, vn_aux, vn_next = struct.unpack_from(
            "<HHIII", vn_bytes, pos
        )
        fname_end = data.find(b"\x00", dynstr_off + vn_file)
        fname = data[dynstr_off + vn_file : fname_end].decode("ascii", "replace")
        if fname == "libc.so.6":
            aux_pos = pos + vn_aux
            for idx in range(vn_cnt):
                (
                    vna_hash,
                    vna_flags,
                    vna_other,
                    vna_name,
                    vna_next,
                ) = struct.unpack_from("<IHHII", vn_bytes, aux_pos)
                if idx == vn_cnt - 1:
                    new_aux_rel = len(vn_bytes) - aux_pos
                    struct.pack_into(
                        "<IHHII",
                        vn_bytes,
                        aux_pos,
                        vna_hash,
                        vna_flags,
                        vna_other,
                        vna_name,
                        new_aux_rel,
                    )
                else:
                    aux_pos += vna_next
            struct.pack_into(
                "<HHIII", vn_bytes, pos, vn_ver, vn_cnt + 1, vn_file, vn_aux, vn_next
            )
            vn_bytes += struct.pack(
                "<IHHII",
                elf_hash(b"GLIBC_ABI_DT_RELR"),
                0,
                99,
                relr_str_vna_name,
                0,
            )
            found_libc = True
            break
        if vn_next == 0:
            break
        pos += vn_next

    if not found_libc:
        raise RuntimeError(f"{src_path}: libc.so.6 entry not found in .gnu.version_r")

    data[new_vn_off : new_vn_off + len(vn_bytes)] = vn_bytes

    # Update .gnu.version_r section header address/offset/size too
    struct.pack_into("<QQQ", data, vn_sh_pos + 0x10, new_vn_addr, new_vn_off, len(vn_bytes))

    # Update DT_VERNEED (0x6ffffffe) in .dynamic
    DT_VERNEED = 0x6FFFFFFE
    for off in range(dynamic_off, dynamic_off + dynamic_sz, 16):
        d_tag, d_val = struct.unpack_from("<QQ", data, off)
        if d_tag == DT_VERNEED:
            struct.pack_into("<QQ", data, off, d_tag, new_vn_addr)

    with open(dst_path, "wb") as f:
        f.write(data)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(f"Usage: {sys.argv[0]} <input.so> <output.so>")
    patch_dt_relr_verneed(sys.argv[1], sys.argv[2])
