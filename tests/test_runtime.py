"""Run the actual 386 runtime with deterministic inputs and mocked DOS interrupts."""

import os
import random
import struct
import subprocess
from datetime import date

import pytest
from unicorn import UC_ARCH_X86, UC_HOOK_INTR, UC_MODE_32, Uc
from unicorn.x86_const import UC_X86_REG_EAX as EAX
from unicorn.x86_const import UC_X86_REG_EBP as EBP
from unicorn.x86_const import UC_X86_REG_EBX as EBX
from unicorn.x86_const import UC_X86_REG_ECX as ECX
from unicorn.x86_const import UC_X86_REG_EDI as EDI
from unicorn.x86_const import UC_X86_REG_EDX as EDX
from unicorn.x86_const import UC_X86_REG_EFLAGS as FLAGS
from unicorn.x86_const import UC_X86_REG_EIP as EIP
from unicorn.x86_const import UC_X86_REG_ESI as ESI
from unicorn.x86_const import UC_X86_REG_ESP as ESP

from blood386.cli import assemble
from blood386.link import flat_image, link

STACK = 0x1FF00C
STOP = 0x1FFFF0
BUF = 0x120000
MASK = (1 << 64) - 1


@pytest.fixture(scope="module")
def runtime(tmp_path_factory):
    folder = tmp_path_factory.mktemp("runtime")
    source = folder / "stub.asm"
    source.write_text(
        "global main, __errno_location\nmain: ret\n__errno_location: mov eax, 0x110000\nret\n"
    )
    obj = folder / "stub.o"
    subprocess.run(["nasm", "-f", "elf32", source, "-o", obj], check=True)
    return link([assemble(folder, False), obj.read_bytes()], 65536)


def new_machine(runtime):
    cpu = Uc(UC_ARCH_X86, UC_MODE_32)
    cpu.mem_map(0, 2 << 20)
    cpu.mem_write(0, flat_image(runtime))
    saved = {EBX: 0x11223344, ESI: 0x55667788, EDI: 0xDEADBEEF, EBP: 0xCAFEBABE}
    for reg, value in saved.items():
        cpu.reg_write(reg, value)

    def call(name, *args):
        cpu.mem_write(STACK, struct.pack("<I" + "I" * len(args), STOP, *args))
        cpu.reg_write(ESP, STACK)
        cpu.emu_start(runtime.symbols[name][1], STOP, count=300_000)
        assert cpu.reg_read(EIP) == STOP and cpu.reg_read(ESP) == STACK + 4
        assert cpu.reg_read(FLAGS) & 0x400 == 0  # direction flag must be clear on return
        assert all(cpu.reg_read(reg) == value for reg, value in saved.items())
        return cpu.reg_read(EAX)

    return cpu, call


@pytest.fixture
def machine(runtime):
    return new_machine(runtime)


def test_network_byte_order(machine):
    cpu, call = machine
    for value in (0, 1, 0x80FF007F11223344, 0xFFFFFFFFFFFFFFFF):
        low, high = struct.unpack("<II", struct.pack("<Q", value))
        assert call("dos_bswap32", low) == int.from_bytes(low.to_bytes(4, "little"), "big")
        swapped = call("dos_bswap64", low, high) | (cpu.reg_read(EDX) << 32)
        assert swapped == int.from_bytes(value.to_bytes(8, "little"), "big")


def division_pairs():
    rng = random.Random(386)
    edges = {0, 1, MASK}
    for n in [8, 16, 31, 32, 33, 62, 63]:
        edges.update([(1 << n) + i for i in (-1, 0, 1)])
    yield from ((a, b) for a in sorted(edges) for b in sorted(edges) if b)
    for _ in range(int(os.environ.get("BLOOD386_RANDOM_PAIRS", "256"))):
        yield rng.getrandbits(64), rng.getrandbits(rng.randint(1, 64)) or 1


def test_division(runtime):
    for index, (a, b) in enumerate(division_pairs()):
        # Unicorn 2.1.4 retains memory across emu_start calls on Windows.
        # Bound each instance's lifetime without resetting the input stream.
        if index % 50_000 == 0:
            cpu, call = new_machine(runtime)
        args = struct.unpack("<4I", struct.pack("<QQ", a, b))
        for signed in (False, True):
            x, y = struct.unpack("<qq", struct.pack("<QQ", a, b)) if signed else (a, b)
            q = abs(x) // abs(y)
            if (x < 0) != (y < 0):
                q = -q
            for op, expected in [("div", q), ("mod", x - q * y)]:
                name = "__" + ("" if signed else "u") + op + "di3"
                low = call(name, *args)
                result = low | (cpu.reg_read(EDX) << 32)
                assert result == expected & MASK, (name, x, y)


@pytest.mark.parametrize("size", [0, 1, 7, 8, 31, 4096, 65537])
def test_memory_operations(machine, size):
    cpu, call = machine
    original = random.Random(size).randbytes(size * 2 + 48)
    for name, src, dst in [
        ("memcpy", 3, size + 7),
        ("memmove", 3, 3),
        ("memmove", 3, 4),
        ("memmove", 11, 3),
        ("memset", 0x1234FF, 5),
    ]:
        cpu.mem_write(BUF, original)
        expected = bytearray(original)
        if name == "memset":
            expected[dst : dst + size] = b"\xff" * size
            operand = src
        else:
            expected[dst : dst + size] = original[src : src + size]
            operand = BUF + src
        assert call(name, BUF + dst, operand, size) == BUF + dst
        assert cpu.mem_read(BUF, len(expected)) == expected


def test_clocks(machine):
    cpu, call = machine

    def dos(cpu, number, _):
        assert number == 0x21
        ah = (cpu.reg_read(EAX) >> 8) & 255
        if ah == 0x2A:
            cpu.reg_write(ECX, today.year)
            cpu.reg_write(EDX, today.month * 256 + today.day)
        else:
            assert ah == 0x2C
            cpu.reg_write(ECX, hour * 256 + minute)
            cpu.reg_write(EDX, second * 256 + ticks)

    cpu.hook_add(UC_HOOK_INTR, dos)

    def clock(index):
        assert call("__wasi_clock_time_get", index, 0, 0, BUF) == 0
        return struct.unpack("<Q", cpu.mem_read(BUF, 8))[0]

    assert call("__wasi_clock_time_get", 2, 0, 0, BUF) == 28
    hour, minute, second, ticks = 23, 59, 59, 99
    for year in range(1980, 2100):
        for month in range(1, 13):
            today = date(year, month, 1)
            days = (today - date(1970, 1, 1)).days
            assert clock(0) == ((days + 1) * 86400 - 1) * 10**9 + 990_000_000, today
    for day in range(5):
        hour, minute, second, ticks = 23, 59, 59, 99
        midnight = (day + 1) * 86400 * 10**9
        assert clock(1) == midnight - 10_000_000
        hour, minute, second, ticks = 0, 0, 0, 0
        assert clock(1) == midnight
        assert clock(1) == midnight


@pytest.mark.parametrize("operation,ah", [("read", 0x3F), ("write", 0x40)])
def test_transfer(machine, operation, ah):
    cpu, call = machine
    name = "__wasi_fd_" + operation
    requests = []

    def dos(cpu, number, _):
        assert number == 0x21
        assert (cpu.reg_read(EAX) >> 8) & 255 == ah
        assert cpu.reg_read(EBX) == 7 and cpu.reg_read(EDX) == BUF + 32
        requests.append(cpu.reg_read(ECX))
        cpu.reg_write(EAX, 0xFFFF0000 | reply)
        cpu.reg_write(FLAGS, (cpu.reg_read(FLAGS) & ~1) | int(error))

    cpu.hook_add(UC_HOOK_INTR, dos)
    for count in [0, 2, 0xFFFFFFFF]:
        assert call(name, 7, BUF, count, BUF + 8) == 28
    for size in [0, 1, 32767, 32768, 65536, 0xFFFFFFFF]:
        for reply, error, expected in [(0, False, 0), (1, False, 0), (6, True, 8), (5, True, 29)]:
            requests.clear()
            cpu.mem_write(BUF, struct.pack("<III", BUF + 32, size, 0xDEADBEEF))
            assert call(name, 7, BUF, 1, BUF + 8) == (expected if size else 0)
            assert requests == ([min(size, 32767)] if size else [])
            transferred = struct.unpack("<I", cpu.mem_read(BUF + 8, 4))[0]
            assert transferred == (0 if not size else 0xDEADBEEF if error else reply)
