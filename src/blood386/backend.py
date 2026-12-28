"""Lower the upstream single-threaded, 32-bit IR to native 80386 objects."""

import re
from pathlib import Path

from llvmlite import binding as llvm

# Select the i386 ABI with eight-byte alignment of i64 and double, and
# request ELF objects explicitly. LLVM resets the module layout at emission,
# so overriding the four-byte SysV alignment in IR alone is insufficient.
# No Windows code, imports, SDK or linker are involved.
TRIPLE = "i386-pc-windows-gnu-elf"
LAYOUT = "e-m:e-p:32:32-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:32-n8:16:32-a:0:32-S32"


def retarget(ir: str) -> str:
    if 'target triple = "wasm32-wasip1"' not in ir:
        raise ValueError("expected 32-bit WASI IR from Blood")
    ir = ir.replace('target triple = "wasm32-wasip1"', f'target triple = "{TRIPLE}"')
    ir = re.sub(
        r'^target datalayout = ".*"$', f'target datalayout = "{LAYOUT}"', ir, flags=re.MULTILINE
    )
    ir = re.sub(r' "(?:target-cpu|target-features|wasm-import-\w+)"="[^"]*"', "", ir)

    # PoolTasks runs inline. Each TLS slot has exactly one instance, and
    # taking its address needs no segment register or TLS support library.
    ir = re.sub(r"(?m)^(@[^ \n]+ = [^;\n]*?)thread_local ", r"\1", ir)
    ir = re.sub(
        r"(?:tail )?call ptr @llvm\.threadlocal\.address\.p0\(ptr (@[\w.$]+)\)",
        r"getelementptr i8, ptr \1, i32 0",
        ir,
    )
    ir = re.sub(r"(?m)^declare ptr @llvm\.threadlocal\.address.*$", "", ir)
    if "@llvm.threadlocal." in ir:
        raise ValueError("unrecognized thread-local operation")

    # The extender reserves the heap once. Keep Blood's allocator and
    # free lists, replacing its WebAssembly virtual-memory boundary only.
    ir = ir.replace("@llvm.wasm.memory.size.i32", "@dos_heap_pages")
    ir = ir.replace("@llvm.wasm.memory.grow.i32", "@dos_no_grow")
    ir = re.sub(r"(@dos_(?:heap_pages|no_grow)\(i32) immarg", r"\1", ir)
    ir = ir.replace("@llvm.trap()", "@dos_trap()")
    # The upstream definitions call llvm.mem* intrinsics, which lower to
    # libcalls on i386. Supply real implementations to avoid self-recursion.
    ir = re.sub(
        r"^define weak ptr @(memcpy|memmove|memset)\(([^\n]*)\) #0 \{\n.*?^\}",
        r"declare ptr @\1(\2)",
        ir,
        flags=re.MULTILINE | re.DOTALL,
    )
    ir = re.sub(
        r"^define weak i32 @(d?printf)\(([^\n]*)\) #0 \{\n.*?^\}",
        r"declare i32 @\1(\2)",
        ir,
        flags=re.MULTILINE | re.DOTALL,
    )
    if "@llvm.wasm." in ir:
        raise ValueError("unsupported WebAssembly intrinsic in Blood output")
    return ir


def compile_ir(folder: Path, *, listing: Path | None = None) -> bytes:
    manifest = (folder / "MANIFEST.txt").read_text(encoding="utf-8")
    if "target: wasm32-wasip1" not in manifest or "native-src:" in manifest:
        raise ValueError("expected a Blood WASI package without native C sources")
    names = re.findall(r"^(\d+-[\w.-]+\.ll) ", manifest, re.MULTILINE)
    if not names:
        raise ValueError("no LLVM modules in Blood manifest")
    llvm.initialize_all_targets()
    llvm.initialize_all_asmprinters()
    machine = llvm.Target.from_triple(TRIPLE).create_target_machine(
        cpu="i386",
        reloc="static",
        codemodel="small",
        opt=2,
    )
    with (
        llvm.create_context() as ctx,
        llvm.parse_assembly(
            f'target triple = "{TRIPLE}"\ntarget datalayout = "{LAYOUT}"', ctx
        ) as program,
    ):
        for name in names:
            source = (folder / name).read_text(encoding="utf-8")
            shard = llvm.parse_assembly(retarget(source), ctx)
            program.link_in(shard)
        program.verify()
        # Whole-program compilation. Keep the public entry and libcall
        # implementations that LLVM itself may call during instruction selection.
        public = {"main", "memcpy", "memset", "memmove", "memcmp", "__errno_location"}
        for symbol in (*program.functions, *program.global_variables):
            if not symbol.is_declaration and symbol.name not in public:
                symbol.linkage = llvm.Linkage.internal
        tuning = llvm.create_pipeline_tuning_options(speed_level=1)
        tuning.loop_vectorization = False
        tuning.slp_vectorization = False
        with llvm.create_pass_builder(machine, tuning) as builder:
            cleanup = llvm.create_new_module_pass_manager()
            cleanup.add_lower_atomic_pass()
            cleanup.add_global_dead_code_eliminate_pass()
            cleanup.run(program, builder)
            builder.getModulePassManager().run(program, builder)
        program.verify()
        if listing:
            listing.write_text(machine.emit_assembly(program), encoding="utf-8")
        return machine.emit_object(program)
