"""Map static i386 ELF relocations into upyle's three LE objects."""

from io import BytesIO
from pathlib import Path
from struct import pack_into, unpack_from

import upyle
from elftools.elf.constants import SH_FLAGS
from elftools.elf.elffile import ELFFile
from elftools.elf.enums import ENUM_RELOC_TYPE_i386 as RELOC

TEXT, DATA, BSS = 1, 2, 3
ENTRY = "dos_start"
Address = tuple[int, int]


def align(value: int, boundary: int) -> int:
    return (value + boundary - 1) & -boundary


def link(objects: list[bytes], heap_bytes: int) -> upyle.LinkedImage:
    files = [ELFFile(BytesIO(obj)) for obj in objects]
    sections: dict[tuple[int, int], Address] = {}
    symbols: dict[str, Address] = {}
    buffers = {TEXT: bytearray(), DATA: bytearray()}
    bss = 0
    for i, elf in enumerate(files):
        if (
            elf["e_machine"] != "EM_386"
            or elf["e_type"] != "ET_REL"
            or elf.elfclass != 32
            or not elf.little_endian
        ):
            raise ValueError("expected a relocatable i386 ELF object")
        for j, section in enumerate(elf.iter_sections()):
            flags = section["sh_flags"]
            if not flags & SH_FLAGS.SHF_ALLOC or section.name == ".eh_frame":
                continue
            if flags & SH_FLAGS.SHF_TLS:
                raise ValueError(f"unsupported TLS segment {section.name}")
            boundary = max(section["sh_addralign"], 1)
            if boundary > 4096:
                raise ValueError(f"alignment too large for DOS segment {section.name}")
            if section["sh_type"] == "SHT_NOBITS":
                bss = align(bss, boundary)
                sections[i, j] = BSS, bss
                bss += section.data_size
            elif section["sh_type"] == "SHT_PROGBITS":
                group = TEXT if flags & SH_FLAGS.SHF_EXECINSTR else DATA
                buf = buffers[group]
                # A single zero byte can consume the next opcode as ModR/M.
                # Use one-byte 386 NOPs across executable section boundaries.
                fill = b"\x90" if group == TEXT else b"\0"
                buf.extend(fill * (-len(buf) % boundary))
                sections[i, j] = group, len(buf)
                buf.extend(section.data())
            else:
                raise ValueError(f"unsupported allocated section {section.name}")
        table = elf.get_section_by_name(".symtab")
        if table is None:
            raise ValueError("expected an ELF symbol table")
        for symbol in table.iter_symbols():
            location = sections.get((i, symbol["st_shndx"]))
            if location and symbol["st_info"]["bind"] != "STB_LOCAL":
                if symbol.name in symbols:
                    raise ValueError(f"duplicate definition of {symbol.name}")
                group, start = location
                symbols[symbol.name] = group, start + symbol["st_value"]

    bss = align(bss, 64)
    symbols["__heap_base"] = BSS, bss
    bss += heap_bytes
    symbols["dos_heap_end"] = BSS, bss
    fixups = []
    missing = set()
    for i, elf in enumerate(files):
        for rel in elf.iter_sections():
            if rel["sh_type"] not in ("SHT_REL", "SHT_RELA"):
                continue
            source = sections.get((i, rel["sh_info"]))
            if not source:
                continue
            group, base = source
            buf = buffers[group]
            table = elf.get_section(rel["sh_link"])
            for r in rel.iter_relocations():
                site = base + r["r_offset"]
                symbol = table.get_symbol(r["r_info_sym"])
                kind = r["r_info_type"]
                if kind not in (RELOC["R_386_PC32"], RELOC["R_386_PLT32"], RELOC["R_386_32"]):
                    raise ValueError(f"unsupported i386 relocation {kind} for {symbol.name}")
                if symbol["st_shndx"] == "SHN_UNDEF":
                    if symbol.name not in symbols:
                        missing.add(symbol.name)
                        continue
                    target, offset = symbols[symbol.name]
                else:
                    if (i, symbol["st_shndx"]) not in sections:
                        raise ValueError(
                            f"unsupported ELF symbol {symbol.name} in {symbol['st_shndx']}"
                        )
                    target, offset = sections[i, symbol["st_shndx"]]
                    offset += symbol["st_value"]
                addend = r["r_addend"] if r.is_RELA() else unpack_from("<i", buf, site)[0]
                offset += addend
                if kind != RELOC["R_386_32"]:
                    # ELF PC32 is relative to the patch itself. A call's
                    # -4 addend accounts for the rest of the instruction.
                    if target != group:
                        raise ValueError("relative reference across LE segments")
                    pack_into("<i", buf, site, offset - site)
                else:
                    # LE stores an unsigned offset. A negative ELF addend
                    # wraps modulo 2**32 when the loader adds the base.
                    pack_into("<I", buf, site, 0)
                    fixups.append((group, site, "off32", target, offset & 0xFFFFFFFF))
    if missing:
        raise ValueError("unavailable on DOS: " + ", ".join(sorted(missing)))
    return upyle.LinkedImage(buffers[TEXT], buffers[DATA], bss, symbols, fixups)


def write_exe(image: upyle.LinkedImage, path: Path, stack_bytes: int) -> None:
    stub = (upyle.STUB_DIR / "dos32a_stub.bin").read_bytes()
    upyle.write_le(image, stub, ENTRY, path, explicit_stack_object=True, stack_size=stack_bytes)


def flat_image(image: upyle.LinkedImage) -> bytes:
    """Resolve LE fixups at uc386.dos_emu's fixed addresses."""
    if image.symbols[ENTRY] != (TEXT, 0):
        raise ValueError("flat image must enter at offset zero")
    data_base = align(len(image.text), 4096)
    bases = {TEXT: 0, DATA: data_base, BSS: 0x100000}
    raw = image.text.ljust(data_base, b"\0") + image.data
    if len(raw) > 0xFF000 or bases[BSS] + image.bss_size > 0x800000:
        raise ValueError("program exceeds uc386.dos_emu's flat memory map")
    for group, site, kind, target, offset in image.fixups:
        if kind != "off32":
            raise ValueError(f"unsupported flat relocation {kind}")
        pack_into("<I", raw, bases[group] + site, (bases[target] + offset) & 0xFFFFFFFF)
    return bytes(raw)
