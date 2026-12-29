"""DOS application traffic against real, loopback-only HTTP and SSH servers."""

import asyncio
import random
import shutil
from contextlib import asynccontextmanager

import asyncssh
import pytest
from uc386 import dos_emu

LOCAL = "127.0.0.1"
# Distinct blocks catch swapped offsets or replaying the first read.
BINARY = bytes(range(256)) + random.Random(386).randbytes(128 * 1024)
TEXT = b"small file\r\nsecond line\r\n"


async def run_guest(dosbox, folder, exe, command, status, slots, relay):
    """Exchange closed files on a private DOSBox mount, one request at a time."""
    folder.mkdir(exist_ok=True)
    shutil.copy(exe, folder)
    for slot in range(slots):
        for prefix in ("RX", "TX"):
            for ext in ("BIN", "OK"):
                (folder / f"{prefix}{slot}.{ext}").write_bytes(b"")
    batch = [
        "@echo off",
        "set DOS32A=/NOWARN:9004",
        f"TRANSFER {command} > STDOUT.BIN",
    ]
    # COMMAND.COM compares an unsigned byte. Testing 256 would wrap to zero.
    if status < 255:
        batch.append(f"if errorlevel {status + 1} goto fail")
    batch += [
        f"if not errorlevel {status} goto fail",
        "echo pass > PASS.TXT",
        ":fail",
        "exit",
    ]
    (folder / "RUN.BAT").write_bytes(("\r\n".join(batch) + "\r\n").encode("ascii"))
    guest = asyncio.create_task(asyncio.to_thread(dosbox, folder))
    replies = []
    try:
        for slot in range(slots):
            ready = folder / f"TX{slot}.OK"
            while not ready.stat().st_size:
                if guest.done():
                    await guest
                    pytest.fail(f"{command} stopped before request {slot}")
                await asyncio.sleep(0.01)
            request = (folder / f"TX{slot}.BIN").read_bytes()
            reply = await asyncio.wait_for(relay(request), timeout=5)
            replies.append(reply)
            (folder / f"RX{slot}.BIN").write_bytes(reply)
            (folder / f"RX{slot}.OK").write_bytes(b"1")
    finally:
        files = await guest
    assert "PASS.TXT" in files, (command, status, files["STDOUT.BIN"].read_bytes()[:512])
    return replies


@pytest.mark.parametrize(
    "path,requests,status,expected",
    [
        ("/text", ["/text"], 0, TEXT),
        ("/binary", ["/binary"], 0, BINARY),
        ("/go", ["/go", "/binary"], 0, BINARY),
        ("/missing", ["/missing"], 4, None),
        ("/loop", ["/loop"] * 4, 2, None),
        ("/short", ["/short"], 2, None),
    ],
)
def test_wget(application, dosbox, tmp_path, path, requests, status, expected):
    exe = application("transfer").exe
    seen = []

    async def respond(reader, writer):
        try:
            head = await reader.readuntil(b"\r\n\r\n")
            target = head.split(b" ", 2)[1].decode("ascii")
            seen.append(target)
            body = {"/text": TEXT, "/binary": BINARY, "/short": TEXT}.get(target, b"")
            redirect = {"/go": "/binary", "/loop": "/loop"}.get(target)
            if redirect:
                header = f"302 Found\r\nLocation: {redirect}".encode()
            else:
                header = b"200 OK" if body else b"404 Not Found"
            writer.write(
                b"HTTP/1.0 " + header + f"\r\nContent-Length: {len(body)}\r\n\r\n".encode()
            )
            writer.write(body[:-1] if target == "/short" else body)
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    async def scenario():
        async with await asyncio.start_server(respond, LOCAL, 0) as server:
            port = server.sockets[0].getsockname()[1]

            async def http(request):
                assert request.startswith(b"GET /") and request.endswith(b"\r\n\r\n")
                reader, writer = await asyncio.open_connection(LOCAL, port)
                try:
                    writer.write(request)
                    await writer.drain()
                    return await reader.read()
                finally:
                    writer.close()
                    await writer.wait_closed()

            await run_guest(
                dosbox,
                tmp_path,
                exe,
                f"wget {path} FETCH.BIN",
                status,
                len(requests),
                http,
            )

    asyncio.run(scenario())
    assert seen == requests
    output = tmp_path / "FETCH.BIN"
    if expected is None:
        assert not output.exists()
    else:
        assert output.read_bytes() == expected


@asynccontextmanager
async def ssh_server(root, host_key, client_key, commands, port=0):
    """Only a disposable key may authenticate. Never invoke a shell."""

    class Server(asyncssh.SSHServer):
        def public_key_auth_supported(self):
            return True

        def validate_public_key(self, username, key):
            return username == "tester" and key == client_key.convert_to_public()

    def execute(process):
        commands.append(process.command)
        if process.command != "report":
            process.exit(127)
            return
        process.stdout.write(b"report ready\r\n")
        process.stderr.write(b"sample warning\r\n")
        process.exit(23)

    async with await asyncssh.create_server(
        Server,
        LOCAL,
        port,
        server_host_keys=[host_key],
        encoding=None,
        process_factory=execute,
        sftp_factory=lambda chan: asyncssh.SFTPServer(chan, chroot=root),
    ) as server:
        yield server.get_port()


def connect(port, trusted, client):
    return asyncssh.connect(
        LOCAL,
        port,
        username="tester",
        config=None,
        agent_path=None,
        client_keys=[client],
        known_hosts=([trusted.convert_to_public()], [], []),
        login_timeout=5,
    )


def test_ssh(application, dosbox, tmp_path):
    app = application("transfer")
    exe, raw = app.exe, app.raw
    trusted, replacement, client = [asyncssh.generate_private_key("ssh-ed25519") for _ in range(3)]
    commands = []

    async def scenario():
        async def execute(request):
            try:
                async with connect(port, trusted, client) as conn:
                    result = await conn.run(request.decode("ascii"), encoding=None, timeout=4)
            except asyncssh.HostKeyNotVerifiable:
                return bytes([255]) + bytes(4) + b"host key rejected\r\n"
            return (
                bytes([result.exit_status])
                + len(result.stdout).to_bytes(4, "big")
                + result.stdout
                + result.stderr
            )

        async with ssh_server(tmp_path, trusted, client, commands) as port:
            ok = await run_guest(dosbox, tmp_path / "ok", exe, "ssh report", 23, 1, execute)
        # Reuse the same address and pinned key, changing only the server identity.
        async with ssh_server(tmp_path, replacement, client, commands, port):
            bad = await run_guest(dosbox, tmp_path / "bad", exe, "ssh report", 255, 1, execute)
        return ok[0], bad[0]

    ok, bad = asyncio.run(scenario())
    assert commands == ["report"]
    assert (tmp_path / "ok/STDOUT.BIN").read_bytes() == b"report ready\r\n"
    assert (tmp_path / "bad/STDOUT.BIN").read_bytes() == b""
    # COMMAND.COM lacks portable stderr redirection. Replay the actual two
    # SSH replies under uc386 to verify the guest's separate DOS handles.
    for packet, code, output, error in (
        (ok, 23, "report ready\n", "sample warning\n"),
        (bad, 255, "", "host key rejected\n"),
    ):
        result = dos_emu.run(
            raw,
            argv=["transfer", "ssh", "report"],
            fs_mode="strict83",
            vfiles_init={b"C:\\RX0.OK": b"1", b"C:\\RX0.BIN": packet},
        )
        assert not result.error and not result.timed_out, result
        assert (result.exit_code, result.stdout, result.stderr) == (code, output, error)
        assert result.vfiles[b"C:\\TX0.BIN"] == b"report"


def test_sftp(application, dosbox, tmp_path):
    exe = application("transfer").exe
    host, client = [asyncssh.generate_private_key("ssh-ed25519") for _ in range(2)]
    remote = tmp_path / "remote"
    remote.mkdir()
    guest = tmp_path / "dos"
    guest.mkdir()
    (guest / "SEND.BIN").write_bytes(BINARY)
    types = []

    async def scenario():
        async with (
            ssh_server(remote, host, client, []) as port,
            connect(port, host, client) as conn,
        ):
            writer, reader, _ = await conn.open_session(subsystem="sftp", encoding=None)

            async def sftp(request):
                # Forward the guest's complete, length-prefixed v3 packets unchanged.
                assert int.from_bytes(request[:4], "big") == len(request) - 4
                types.append(request[4])
                writer.write(request)
                await writer.drain()
                header = await reader.readexactly(4)
                size = int.from_bytes(header, "big")
                assert 0 < size < 262144
                return header + await reader.readexactly(size)

            blocks = (len(BINARY) + 32767) // 32768
            packets = await run_guest(dosbox, guest, exe, "sftp", 0, 6 + 2 * blocks, sftp)
            assert types == [1, 3] + [6] * blocks + [4, 3] + [5] * blocks + [4, 3]
            assert packets[-1][4] == 101  # SSH_FXP_STATUS
            assert int.from_bytes(packets[-1][9:13], "big") == 2  # SSH_FX_NO_SUCH_FILE

    asyncio.run(scenario())
    assert (remote / "sample.bin").read_bytes() == BINARY
    assert (guest / "GET.BIN").read_bytes() == BINARY
    assert not (remote / "missing.bin").exists()
