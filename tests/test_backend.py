"""Backend and driver failure modes that do not need a Blood installation."""

import subprocess

import pytest

from blood386.backend import retarget
from blood386.cli import command_line, execute
from blood386.link import link

HEADER = 'target triple = "wasm32-wasip1"\n'


def test_retarget_leaves_string_data_alone():
    literal = '@s = constant [25 x i8] c"thread_local @llvm.trap()"'
    result = retarget(HEADER + literal + "\ndeclare void @llvm.trap()\n")
    assert literal in result
    assert "declare void @dos_trap()" in result


def test_one_static_slot_per_thread_local():
    result = retarget(
        HEADER
        + """
@counter = hidden thread_local global i64 0, align 8
declare ptr @llvm.threadlocal.address.p0(ptr)
  %p = call ptr @llvm.threadlocal.address.p0(ptr @counter)
"""
    )
    assert "@counter = hidden global" in result
    assert "getelementptr i8, ptr @counter" in result
    assert "threadlocal.address" not in result


def test_unsupported_target_or_intrinsic():
    with pytest.raises(ValueError, match="WASI"):
        retarget('target triple = "x86_64-unknown-linux-gnu"')
    with pytest.raises(ValueError, match="unsupported target intrinsic"):
        retarget(HEADER + "declare void @llvm.wasm.unsupported()")


def test_unimplemented_thread_import_fails_link(tmp_path):
    source = tmp_path / "thread.asm"
    obj = tmp_path / "thread.o"
    source.write_text("bits 32\nextern pthread_create\ncall pthread_create\n")
    subprocess.run(["nasm", "-f", "elf32", source, "-o", obj], check=True)
    with pytest.raises(ValueError, match="unavailable on DOS: pthread_create"):
        link([obj.read_bytes()], 65536)


@pytest.mark.parametrize(
    "args",
    [
        ["build", "--flat", "one.bin", "-o", "one.bin"],
        ["build", "-o", "package.blood"],
        ["build", "--asm", "main.blood"],
        ["build", "--object", "math.o", "-o", "math.o"],
    ],
)
def test_output_collisions_are_rejected_before_compiling(tmp_path, args):
    with pytest.raises(ValueError, match="separate path|overwrite Blood"):
        execute(command_line(args), tmp_path)


@pytest.mark.parametrize("size", ["-1", "0", "63", "65537", "abc"])
def test_invalid_memory_sizes(size):
    for flag in ("--heap-kib", "--stack-kib"):
        with pytest.raises(SystemExit) as exc:
            command_line(["build", flag, size])
        assert exc.value.code == 2


def test_run_passes_arguments_verbatim():
    args = ["--stdin", "two words", "", "--", "-7"]
    opts = command_line(["run", "example", "--", *args])
    assert opts.params == args
    assert opts.stdin is None
