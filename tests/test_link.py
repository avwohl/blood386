"""Exercise the linker with small, independently assembled i386 objects."""

import struct
import subprocess

import pytest
from uc386 import dos_emu

from blood386.link import BSS, DATA, TEXT, flat_image, link, write_exe


def obj(folder, name, code, fmt="elf32"):
    source = folder / (name + ".asm")
    output = folder / (name + ".o")
    source.write_text(code)
    subprocess.run(["nasm", "-f", fmt, source, "-o", output], check=True)
    return output.read_bytes()


@pytest.fixture
def sample(tmp_path):
    entry = obj(
        tmp_path,
        "entry",
        """
        global dos_start
        extern say, message, scratch
        section .text
        dos_start:
            call say
            mov eax, 4c00h
            int 21h
        section .data
        dd message+1, scratch+4
        section .bss
        resb 1
        """,
    )
    worker = obj(
        tmp_path,
        "worker",
        """
        global say, message, scratch
        section .text align=16
        say:
            mov edx, message-1
            inc edx
            mov ebx, 1
            mov ecx, 3
            mov ah, 40h
            int 21h
            ret
        section .data align=32
        message db 'Y', 'E', 'S'
        section .bss align=64
        scratch resb 20
        """,
    )
    return link([entry, worker], 65536)


def test_relative_calls_absolute_data_and_bss(sample):
    assert sample.symbols["say"] == (TEXT, 16)
    assert sample.symbols["message"] == (DATA, 32)
    assert sample.symbols["scratch"] == (BSS, 64)
    assert sample.symbols["__heap_base"] == (BSS, 128)
    assert sample.symbols["dos_heap_end"] == (BSS, 128 + 65536)
    raw = flat_image(sample)
    assert struct.unpack_from("<i", raw, 1)[0] == 16 - 5
    assert struct.unpack_from("<II", raw, 4096) == (4096 + 33, 0x100000 + 68)
    assert dos_emu.run(raw).stdout == "YES"


def test_odd_section_padding(tmp_path):
    first = obj(tmp_path, "first", "section .text\nret\nsection .data\ndb 1\n")
    second = obj(tmp_path, "second", "section .text align=16\nret\nsection .data align=16\ndb 2\n")
    image = link([first, second], 0)
    assert image.text == b"\xc3" + b"\x90" * 15 + b"\xc3"
    assert image.data == b"\x01" + bytes(15) + b"\x02"


@pytest.fixture
def negative_addend(tmp_path):
    code = obj(
        tmp_path,
        "negative",
        """
        global dos_start
        section .text
        dos_start:
            mov edx, message-1
            inc edx
            mov ebx, 1
            mov ecx, 2
            mov ah, 40h
            int 21h
            mov eax, 4c00h
            int 21h
        section .data
        message db 'O', 'K'
        """,
    )
    return link([code], 65536)


def test_negative_addend_dos(negative_addend, tmp_path, dosbox):
    write_exe(negative_addend, tmp_path / "NEG.EXE", 65536)
    (tmp_path / "RUN.BAT").write_bytes(b"@echo off\r\nNEG.EXE > NEG.OUT\r\nexit\r\n")
    assert dosbox(tmp_path)["NEG.OUT"].read_bytes() == b"OK"


def test_negative_addend_flat(negative_addend):
    assert dos_emu.run(flat_image(negative_addend)).stdout == "OK"


def test_oversized_flat_heap(sample):
    sample.bss_size = 0x700001
    with pytest.raises(ValueError, match="flat memory map"):
        flat_image(sample)


def test_duplicate_definition(tmp_path):
    unit = obj(tmp_path, "unit", "global duplicate\nduplicate: ret\n")
    with pytest.raises(ValueError, match="duplicate definition of duplicate"):
        link([unit, unit], 65536)


@pytest.mark.parametrize(
    "code,fmt,message",
    [
        ("ret", "elf64", "i386 ELF"),
        ("section .bss align=8192\nresb 8", "elf32", "alignment too large"),
        ("section .tdata tls alloc write progbits\ndd 1", "elf32", "TLS"),
        ("section .data\ntable: dd 1\nsection .text\ncall table", "elf32", "relative reference"),
        (
            "section .data\ntable: db 1\nsection .text\ndw table",
            "elf32",
            "unsupported i386 relocation",
        ),
    ],
)
def test_reject_invalid_objects(tmp_path, code, fmt, message):
    unit = obj(tmp_path, "invalid", code, fmt)
    with pytest.raises(ValueError, match=message):
        link([unit], 65536)
