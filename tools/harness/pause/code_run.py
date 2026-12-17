"""One authorized XEX on a fresh Xenia profile. Read the guest raster only via MCP."""
from hashlib import sha256
import json
import os
from pathlib import Path
import socket
import struct

import admit
import private
import surface
from code_build import BASE_RESULT, SITES
from code_checks import PAIRS, confirm, require, unpack
from probe import vm

WORK = private.WORK
digest = private.b.digest
start = 0x8201e694
length = 2300


def exercise(call, title, binary, report):
    call("bootstrap", {})
    plan = call("launch_plan", dict(system="x360", content_path=str(title)))
    args = dict(plan["preferred_launcher"]["args"], start_frozen=True)
    require(args["content_path"] == str(title) and args["system"] == "x360", "content plan")
    display, _ = surface.private()
    require(not surface.windows(display), "occupied display")
    opened = call("launch", args)
    launch = report["launch"] = opened["launch_id"]
    try:
        status = call("status", {})
        private.a.check_status(status, launch, 0)
        pid = status["runtime_instance"]["emulator_pid"]
        exe = Path("/proc") / str(pid) / "exe"
        require(opened["connected"] and opened["launched"] and opened["pid"] == pid and
                status["launch_start"]["controlled"] is True and
                exe.resolve(strict=True) == binary and digest(exe) == report["binary"] and
                status["emulator_identity"]["content"] == str(title) and
                digest(title) == report["xex"], "Code launch identity")
        owner = surface.bind(display, pid)
        report["owner"] = owner

        def stopped(frame):
            private.a.check_status(call("status", {}), launch, frame)
            require(surface.windows(display) == [owner], "surface changed")

        def step(previous, frame):
            response = call("step", {"count": frame-previous})
            require(response["state"] == "frozen" and response["status"] == "completed" and
                    response["frame_before"] == previous and response["frame"] == frame and
                    response["requested"] == response["completed"] == frame-previous, "stepping")
            stopped(frame)

        def capture(frame):
            png = WORK/f"frame-{frame}.png"
            reply = call("screenshot", {"save_path": str(png)})
            meta = reply.get("provenance", reply)
            require(png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" and
                    digest(png) == meta["sha256"], "guest image")
            stopped(frame)
            return dict(png=png.name, image=meta["sha256"])

        def sample(frame):
            def read(method, args):
                data = call(method, args)
                require(data["execution_state"] == "frozen" and data["frame"] == frame, "memory stop")
                return data

            cpu = private.a.read_registers(call, frame)
            row = {k[9:]: v for k,v in cpu.items() if k.startswith("cpu.code.")}
            image = capture(frame)
            print("PPC", frame, row)
            raw = title.read_bytes()
            offset = struct.unpack_from(">I", raw, 8)[0] + start - 0x82000000
            code = b"".join(vm(read, start, length))
            count = int.from_bytes(b"".join(vm(read, 0x83c9337c, 4)), "big")
            require(code == raw[offset:offset+length] and count == frame, "PresentCode VM / frame")
            require(private.a.read_registers(call, frame) == cpu, "register drift")
            witness = {k:v for k,v in row.items() if "." not in k}
            for name in ("label", "value"):
                witness[name] = unpack(row, name)
            entry = dict(frame=frame, thread=cpu["thread.id"], witness=witness,
                         present=sha256(code).hexdigest(), **image)
            report["samples"].append(entry)
            confirm(witness, PAIRS[report["variant"]][1], frame, entry["thread"])

        step(0, 60)
        report["menu"] = capture(60)
        frame = 60
        for tail in (120, 18):
            reply = call("tap", dict(buttons=["a"], press_frames=12, after_frames=tail))
            require(reply["state"] == "frozen" and reply["tapped"] == ["a"] and
                    reply["press_frames"] == 12 and reply["after_frames"] == tail, "menu input")
            frame += 12+tail
            stopped(frame)
        step(frame, 360)
        sample(360)
        step(360, 361)
        sample(361)
        x, y = [s["witness"] for s in report["samples"]]
        require(y["tick"] == x["tick"]+1 and y["hits"] == x["hits"]+1, "code progress")
        report["diagnostic"] = "stable"
    finally:
        reply = call("stop", {"launch_id": launch})
        require(reply["stopped"] and reply["processes"]["completed"], "stop")
        report["stopped"] = True


def main():
    variant = os.environ["VARIANT"]
    title = Path("/pair") / variant / "game.xex"
    binary = private.JIT / "xenia_canary"
    plan = private.a.checked_json(private.JIT / "result.json", os.environ["BUILD_SHA"])
    require(plan["base"] == BASE_RESULT and plan["sites"] == list(SITES) and
            digest(binary) == plan["binary"] and digest(title) == PAIRS[variant][0] and
            digest(admit.SERVER) == admit.SERVER_SHA, "identity")
    for name, pin in plan["outputs"].items():
        require(digest(private.JIT / "src/xenia" / name) == pin, "private source")
    for name in ("emu-home", "runtime"):
        (WORK/name).mkdir()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
    env = dict(os.environ, EMUCAP_REPO_ROOT=str(private.d.EMU), EMUCAP_PORT=port,
               EMUCAP_EMU_HOME=str(WORK/"emu-home"), EMUCAP_NATIVE_RUNTIME_DIR=str(WORK/"runtime"),
               EMUCAP_XENIA_DETERMINISTIC="1", EMUCAP_DET_TRACE="0", EMUCAP_XENIA_SCHED_TRACE="0",
               EMUCAP_XENIA_EXE=str(binary), EMUCAP_XENIA_BIN=str(private.d.NATIVE/"emucap-xenia-host"))
    report = dict(qualification=False, variant=variant, xex=digest(title), binary=plan["binary"],
                  diagnostic="started", stopped=False, samples=[])
    client = private.Mcp(str(admit.SERVER), env, str(WORK))
    journal = WORK/"calls.jsonl"
    try:
        with journal.open("x") as stream:
            require(digest(Path("/proc")/str(client.proc.pid)/"exe") == admit.SERVER_SHA, "active MCP")
            exercise(private.journal(client, stream), title, binary, report)
    finally:
        client.close()
        report["calls"] = digest(journal)
        with (WORK/"diagnostic.json").open("x") as f:
            json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
