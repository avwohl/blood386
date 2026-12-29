"""Build the optional FreeDOS network test client with Zig's i386 C compiler."""

import concurrent.futures
import hashlib
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path
from urllib.request import urlopen

import ziglang

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build/native"
PORT = ROOT / "native"
ZIG = next(Path(ziglang.__file__).parent.glob("zig.exe" if sys.platform == "win32" else "zig"))
DEPS = [
    (
        "lwip-tcpip/lwip",
        "STABLE-2_2_1_RELEASE",
        "ce0b7461c0ad9602c376f0bf07c5eb7253b48c7bf66f011c6bf3e2a96731c539",
    ),
    (
        "libssh2/libssh2",
        "libssh2-1.11.1",
        "82b35c61c78b475647bdc981a183c5b5ab0d979e1caee94186e8f9150f2b0d0d",
    ),
    (
        "Mbed-TLS/mbedtls",
        "v3.6.8",
        "c598679966bb634caa89714fb1b67dc355e99514457f989e0770fd79d2939474",
    ),
]


def source(repo, tag, digest):
    archive = BUILD / (tag + ".tgz")
    if not archive.is_file():
        url = f"https://codeload.github.com/{repo}/tar.gz/refs/tags/{tag}"
        with urlopen(url, timeout=90) as response:
            data = response.read()
    else:
        data = archive.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"incorrect SHA-256 for {tag}")
    if not archive.exists():
        archive.write_bytes(data)
    folder = BUILD / (repo.split("/")[1] + "-" + tag.removeprefix("v"))
    if not folder.is_dir():
        with tarfile.open(archive) as tar:
            tar.extractall(BUILD, filter="data")
    return folder


def lower_swap(match):
    # LLVM emits 486 BSWAP even with -march=i386. Preserve all other
    # registers and flags, including when the destination has no byte halves.
    reg = match[1]
    swap = "" if reg == "eax" else f"\txchgl %{reg}, %eax\n"
    return swap + "\tpushfl\n\txchgb %al, %ah\n\troll $16, %eax\n\txchgb %al, %ah\n\tpopfl\n" + swap


def libraries():
    BUILD.mkdir(exist_ok=True, parents=True)
    ip, ssh, tls = (source(*dep) for dep in DEPS)
    core = ip / "src/core"
    parts = [*core.glob("*.c"), *(core / "ipv4").glob("*.c"), ip / "src/netif/ethernet.c"]
    sources = (ssh / "src/Makefile.inc").read_text().split("HHEADERS")[0]
    parts.extend(ssh / "src" / f for f in re.findall(r"[\w-]+\.c\b", sources))
    parts.extend((tls / "library").glob("*.c"))
    includes = [PORT, ip / "src/include", tls / "include", tls / "library", ssh / "include"]
    flags = [
        "-target",
        "i386-linux-musl",
        "-march=i386",
        "-Oz",
        "-ffreestanding",
        "-nostdinc",
        "-isystem",
        ZIG.parent / "lib/include",
        "-isystem",
        ZIG.parent / "lib/libc/include/x86-linux-musl",
        "-isystem",
        ZIG.parent / "lib/libc/include/generic-musl",
        "-fno-stack-protector",
        "-fno-pic",
        "-fno-pie",
        "-fno-unwind-tables",
        "-fno-asynchronous-unwind-tables",
        "-ffunction-sections",
        "-fdata-sections",
        "-DMBEDTLS_CONFIG_FILE=<net_tls.h>",
        "-DHAVE_CONFIG_H",
        "-D_GNU_SOURCE",
        *[f"-I{path}" for path in includes],
    ]
    objects = BUILD / "obj"
    objects.mkdir(exist_ok=True)
    headers = [*PORT.rglob("*.h"), Path(__file__)]

    def compile_one(src):
        obj = objects / (src.parent.name + "_" + src.stem + ".o")
        if not obj.exists() or obj.stat().st_mtime < max(
            p.stat().st_mtime for p in [src, *headers]
        ):
            assembly = obj.with_suffix(".s")
            subprocess.run([ZIG, "clang", *flags, "-S", src, "-o", assembly], check=True)
            text = assembly.read_text(encoding="utf-8")
            if "bswap" in text:
                text = re.sub(
                    r"(?m)^[ \t]*bswapl?[ \t]+%(e(?:[abcd]x|bp|[sd]i))\b.*", lower_swap, text
                )
                assembly.write_text(text, encoding="utf-8")
            subprocess.run([ZIG, "clang", *flags[:4], "-c", assembly, "-o", obj], check=True)
        return obj

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        return list(pool.map(compile_one, sorted(parts) + sorted(PORT.glob("*.c"))))


def build():
    obj = BUILD / "network.o"
    BUILD.mkdir(exist_ok=True, parents=True)
    packet = BUILD / "packet.o"
    subprocess.run(["nasm", "-f", "elf32", PORT / "packet.asm", "-o", packet], check=True)
    roots = [
        "net_start",
        "net_http",
        "net_ssh",
        "net_send",
        "net_read",
        "net_stop",
        "net_done",
        "net_status",
    ]
    subprocess.run(
        [
            ZIG,
            "ld.lld",
            "-m",
            "elf_i386",
            "-r",
            "--gc-sections",
            *["-u" + s for s in roots],
            *libraries(),
            packet,
            "-o",
            obj,
        ],
        check=True,
    )
    package = BUILD / "transfer"
    package.mkdir(exist_ok=True)
    for file in [
        *PORT.glob("*.blood"),
        ROOT / "tests/transfer/sftp.blood",
        ROOT / "tests/transfer/http.blood",
    ]:
        shutil.copy(file, package)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "blood386",
            "build",
            package,
            "--object",
            obj,
            "--heap-kib",
            "4096",
            "--stack-kib",
            "512",
            "-o",
            BUILD / "NETTEST.EXE",
        ],
        check=True,
    )


if __name__ == "__main__":
    build()
