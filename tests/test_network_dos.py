"""Exercise the native network stack in a real FreeDOS guest with a virtual NIC."""

import asyncio
import datetime
import hashlib
import ipaddress
import os
import random
import secrets
import ssl
import subprocess
import zipfile
from pathlib import Path

import asyncssh
import pytest

HOST = "127.0.0.1"
GATEWAY = "10.0.2.2"  # QEMU user-mode gateway routes to host loopback.
ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = bytes(range(256)) + random.Random(386).randbytes(128 * 1024)


def boot(freedos, exe, folder, command, inputs, status, packet=False):
    loader = folder / "CAPTURE.COM"
    subprocess.run(["nasm", "-f", "bin", ROOT / "tests/capture.asm", "-o", loader], check=True)
    lines = ["@echo off", "set DOS32A=/NOWARN:9004"]
    if packet:
        with zipfile.ZipFile(os.environ["CRYNWR_ZIP"]) as z:
            inputs["NE2000.COM"] = z.read("DRIVERS/CRYNWR/NE2000.COM")
        lines += ["NE2000 0x60 9 0x300", "if errorlevel 1 goto fail"]
    driver = "pkt" if packet else "ne2k"
    lines.append(f"CAPTURE {driver} {command} > OUT.TXT")
    if status < 255:
        lines.append(f"if errorlevel {status + 1} goto fail")
    lines += [f"if not errorlevel {status} goto fail", "echo pass > PASS.TXT", ":fail", "DONE.COM"]
    files = {
        "NET.RND": secrets.token_bytes(1024),
        "RUN.BAT": ("\r\n".join(lines) + "\r\n").encode("ascii"),
        **inputs,
    }
    for name, data in files.items():
        (folder / name).write_bytes(data)
    result = freedos([exe, loader, *inputs, "NET.RND"], {}, network=True)
    assert "PASS.TXT" in result, (command, result.get("ERR.TXT"), result.get("OUT.TXT"))
    assert result["NET.RND"] == b""
    return result


@pytest.mark.parametrize(
    "packet,path,status",
    [(False, "/go", 0), (True, "/data", 0), (False, "/missing", 4), (False, "/short", 2)],
)
def test_native_http(network_exe, freedos, tmp_path, packet, path, status):
    if packet and not os.environ.get("CRYNWR_ZIP"):
        pytest.skip("set CRYNWR_ZIP for the INT 60h packet driver test")
    seen = []

    async def serve(reader, writer):
        head = await reader.readuntil(b"\r\n\r\n")
        target = head.split()[1].decode("ascii")
        seen.append(target)
        if target == "/go":
            writer.write(b"HTTP/1.0 302 Found\r\nLocation: /data\r\nContent-Length: 0\r\n\r\n")
        elif target == "/missing":
            writer.write(b"HTTP/1.0 404 Not Found\r\nContent-Length: 0\r\n\r\n")
        else:
            data = PAYLOAD if target == "/data" else b"truncated"
            writer.write(
                b"HTTP/1.0 200 OK\r\nContent-Length: "
                + str(len(PAYLOAD)).encode()
                + b"\r\n\r\n"
                + data
            )
        await writer.drain()
        writer.close()

    async def scenario():
        async with await asyncio.start_server(serve, HOST, 0) as server:
            port = server.sockets[0].getsockname()[1]
            return await asyncio.to_thread(
                boot,
                freedos,
                network_exe,
                tmp_path,
                f"wget {GATEWAY} {port} {path} GET.BIN",
                {},
                status,
                packet,
            )

    files = asyncio.run(scenario())
    assert seen == (["/go", "/data"] if path == "/go" else [path])
    if status:
        assert "GET.BIN" not in files
    else:
        assert files["GET.BIN"] == PAYLOAD


def tls_server(folder, address):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "FreeDOS network test")])
    now = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(address))]),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    credentials = folder / "server.pem"
    credentials.write_bytes(
        cert.public_bytes(serialization.Encoding.PEM)
        + key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(credentials)
    return ctx, cert.public_bytes(serialization.Encoding.DER)


@pytest.mark.parametrize("valid", [True, False])
def test_native_https(network_exe, freedos, tmp_path, valid):
    ctx, der = tls_server(tmp_path, GATEWAY if valid else "192.0.2.1")
    requests = []

    async def serve(reader, writer):
        requests.append(await reader.readuntil(b"\r\n\r\n"))
        writer.write(b"HTTP/1.0 200 OK\r\nContent-Length: 6\r\n\r\nsecure")
        await writer.drain()
        writer.close()

    async def scenario():
        async with await asyncio.start_server(serve, HOST, 0, ssl=ctx) as server:
            port = server.sockets[0].getsockname()[1]
            return await asyncio.to_thread(
                boot,
                freedos,
                network_exe,
                tmp_path,
                f"https {GATEWAY} {port} / GET.BIN",
                {"CA.DER": der},
                0 if valid else 255,
            )

    files = asyncio.run(scenario())
    if valid:
        assert len(requests) == 1 and files["GET.BIN"] == b"secure"
    else:
        assert not requests and "GET.BIN" not in files
        assert b"network error -8" in files["ERR.TXT"]


@pytest.mark.parametrize("action", ["ssh", "changed", "sftp"])
def test_native_ssh(network_exe, freedos, tmp_path, action):
    key = asyncssh.generate_private_key("ecdsa-sha2-nistp256")
    pin = asyncssh.generate_private_key("ecdsa-sha2-nistp256") if action == "changed" else key
    password = secrets.token_hex(16)
    commands = []
    attempts = []
    remote = tmp_path / "remote"
    remote.mkdir()

    class Server(asyncssh.SSHServer):
        def password_auth_supported(self):
            return True

        def validate_password(self, username, pw):
            attempts.append(username)
            return username == "tester" and pw == password

    def execute(process):
        commands.append(process.command)
        if process.command != "report":
            process.exit(127)
            return
        process.stdout.write(b"report ready\r\n")
        process.stderr.write(b"sample warning\r\n")
        process.exit(23)

    async def scenario():
        async with await asyncssh.create_server(
            Server,
            HOST,
            0,
            server_host_keys=[key],
            encoding=None,
            process_factory=execute,
            sftp_factory=lambda chan: asyncssh.SFTPServer(chan, chroot=remote),
        ) as server:
            addr = f"{GATEWAY} {server.get_port()} tester"
            inputs = {
                "NET.PWD": password.encode(),
                "HOST.SHA": hashlib.sha256(pin.public_data).digest(),
            }
            if action == "sftp":
                inputs["SEND.BIN"] = PAYLOAD
                cmd, status = f"sftp {addr}", 0
            else:
                cmd, status = f"ssh {addr} report", 23 if action == "ssh" else 255
            return await asyncio.to_thread(
                boot, freedos, network_exe, tmp_path, cmd, inputs, status
            )

    files = asyncio.run(scenario())
    if action == "ssh":
        assert commands == ["report"]
        assert files["OUT.TXT"] == b"report ready\r\n"
        assert files["ERR.TXT"] == b"sample warning\r\n"
    elif action == "changed":
        assert not attempts and not commands
        assert b"network error -9" in files["ERR.TXT"]
    else:
        assert files["GET.BIN"] == PAYLOAD
        assert (remote / "sample.bin").read_bytes() == PAYLOAD
