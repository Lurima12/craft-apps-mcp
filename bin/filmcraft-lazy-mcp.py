#!/usr/bin/env python3
"""Lazy MCP proxy for FilmCraft.

Stays alive without the GUI. Tool calls go to the running FilmCraft window
when it has a --control port, otherwise to a headless FilmCraft session.
The window is rediscovered on every call, so opening/closing FilmCraft needs
no OpenCode restart.
"""
import json
import os
import re
import select
import shutil
import subprocess
import sys
import time

APP_ID = "ai.storyteller.filmcraft"
CLI_BIN = "filmcraft-cli"
TOKEN_FILE = os.environ.get(
    "FILMCRAFT_CONTROL_TOKEN_FILE",
    os.path.expanduser("~/.config/filmcraft/control-token"),
)


def resolve_backend_command(mcp_args, tok):
    """Return (cmd, env) for Flatpak, native .deb/.rpm, or AppImage override."""
    override = os.environ.get("CRAFT_FILMCRAFT_CLI") or os.environ.get("FILMCRAFT_CLI")
    appimage = os.environ.get("CRAFT_FILMCRAFT_APPIMAGE") or os.environ.get("FILMCRAFT_APPIMAGE")
    backend = os.environ.get("CRAFT_BACKEND", "auto").lower()
    env = os.environ.copy()
    if tok:
        env["FILMCRAFT_CONTROL_TOKEN"] = tok

    if override:
        return [override] + mcp_args, env

    if backend in ("native", "deb", "rpm"):
        cli = shutil.which(CLI_BIN)
        if not cli:
            raise RuntimeError(f"{CLI_BIN} not found in PATH (CRAFT_BACKEND={backend})")
        return [cli] + mcp_args, env

    if backend == "appimage":
        if appimage and os.access(appimage, os.X_OK):
            return [appimage] + mcp_args, env
        raise RuntimeError("set CRAFT_FILMCRAFT_APPIMAGE to an executable AppImage or CLI-capable path")

    flatpak_ok = subprocess.run(
        ["flatpak", "info", APP_ID],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode == 0 if shutil.which("flatpak") else False

    if backend in ("auto", "flatpak") and flatpak_ok:
        cmd = ["flatpak", "run"]
        if tok:
            cmd.append(f"--env=FILMCRAFT_CONTROL_TOKEN={tok}")
        cmd += ["--command=" + CLI_BIN, APP_ID] + mcp_args
        return cmd, env

    if backend == "flatpak":
        raise RuntimeError(f"Flatpak app {APP_ID} is not installed")

    if backend != "auto":
        raise RuntimeError(f"unknown CRAFT_BACKEND={backend} (use auto|flatpak|native|appimage)")

    cli = shutil.which(CLI_BIN)
    if cli:
        return [cli] + mcp_args, env
    if appimage and os.access(appimage, os.X_OK):
        return [appimage] + mcp_args, env
    raise RuntimeError(
        f"filmcraft not found. Install Flatpak ({APP_ID}), native {CLI_BIN} (.deb/.rpm), "
        "or set CRAFT_FILMCRAFT_CLI / CRAFT_FILMCRAFT_APPIMAGE."
    )


def log(msg):
    print(f"filmcraft-lazy-mcp: {msg}", file=sys.stderr, flush=True)


def control_token():
    tok = os.environ.get("FILMCRAFT_CONTROL_TOKEN")
    if tok:
        return tok.strip()
    try:
        if not os.path.exists(TOKEN_FILE) or os.path.getsize(TOKEN_FILE) == 0:
            os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
            raw = os.urandom(32).hex()
            fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(raw)
        with open(TOKEN_FILE) as f:
            tok = f.read().strip()
        if re.fullmatch(r"[0-9a-fA-F]{64}", tok):
            return tok
    except Exception as exc:
        log(f"token error: {exc}")
    return None


def find_port():
    """Find FilmCraft's --control port. Returns int or None."""
    try:
        out = subprocess.run(
            ["ps", "-eo", "args"], capture_output=True, text=True, timeout=5
        ).stdout
        m = re.search(r"filmcraft.*--control[= ](\d+)", out)
        if m and m.group(1) != "0":
            return int(m.group(1))
    except Exception:
        pass
    try:
        out = subprocess.run(
            ["ss", "-tlpn"], capture_output=True, text=True, timeout=5
        ).stdout
        for line in out.splitlines():
            if "filmcraft" in line.lower():
                m = re.search(r":(\d+)\s", line)
                if m:
                    return int(m.group(1))
    except Exception:
        pass
    return None


class Backend:
    def __init__(self, bridge_port=None):
        self.bridge_port = bridge_port
        mcp_args = ["mcp"]
        if bridge_port is not None:
            mcp_args += ["--bridge", f"127.0.0.1:{bridge_port}"]
        tok = control_token()
        cmd, env = resolve_backend_command(mcp_args, tok)
        self.proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            env=env,
        )
        self.next_id = 1
        self.initialized = False

    def alive(self):
        return self.proc.poll() is None

    def close(self):
        try:
            self.proc.terminate()
            self.proc.wait(timeout=2)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass

    def _write(self, obj):
        self.proc.stdin.write(json.dumps(obj) + "\n")
        self.proc.stdin.flush()

    def _read_response(self, want_id, timeout=120):
        end = time.time() + timeout
        while time.time() < end:
            r, _, _ = select.select([self.proc.stdout], [], [], 0.2)
            if not r:
                if not self.alive():
                    raise RuntimeError("backend exited")
                continue
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError("backend closed stdout")
            try:
                obj = json.loads(line)
            except Exception:
                continue
            if obj.get("id") == want_id:
                return obj
        raise TimeoutError("backend response timeout")

    def initialize(self):
        if self.initialized:
            return
        req_id = self.next_id
        self.next_id += 1
        self._write(
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "filmcraft-lazy-mcp", "version": "1.0"},
                },
            }
        )
        resp = self._read_response(req_id, timeout=30)
        if "error" in resp:
            raise RuntimeError(resp["error"])
        self._write({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        self.initialized = True
        self.init_result = resp.get("result", {})

    def request(self, method, params=None, timeout=120):
        self.initialize()
        req_id = self.next_id
        self.next_id += 1
        self._write(
            {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
        )
        return self._read_response(req_id, timeout=timeout)


class Proxy:
    def __init__(self):
        self.headless = None
        self.bridge = None
        self.bridge_port = None

    def get_headless(self):
        if self.headless is None or not self.headless.alive():
            self.headless = Backend(None)
        return self.headless

    def get_bridge(self, port):
        if self.bridge is not None and self.bridge_port != port:
            self.bridge.close()
            self.bridge = None
        if self.bridge is None or not self.bridge.alive():
            self.bridge = Backend(port)
            self.bridge_port = port
        return self.bridge

    def close(self):
        for b in (self.headless, self.bridge):
            if b is not None:
                b.close()


def main():
    proxy = Proxy()
    try:
        for raw in sys.stdin:
            raw = raw.strip()
            if not raw:
                continue
            try:
                msg = json.loads(raw)
            except Exception:
                continue
            method = msg.get("method")
            req_id = msg.get("id")
            is_notification = "id" not in msg

            if method == "initialize":
                try:
                    backend = proxy.get_headless()
                    backend.initialize()
                    result = getattr(backend, "init_result", {})
                    out = {"jsonrpc": "2.0", "id": req_id, "result": result}
                except Exception as exc:
                    out = {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32603, "message": str(exc)},
                    }
                sys.stdout.write(json.dumps(out) + "\n")
                sys.stdout.flush()
                continue

            if is_notification:
                # notifications/initialized etc. handled per-backend on init.
                continue

            if method == "ping":
                sys.stdout.write(
                    json.dumps({"jsonrpc": "2.0", "id": req_id, "result": {}}) + "\n"
                )
                sys.stdout.flush()
                continue

            if method == "server/discover":
                # FilmCraft 0.21 backend speaks legacy MCP only. Reject the
                # modern probe so clients fall back to the legacy handshake.
                out = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": "Method not found"},
                }
                sys.stdout.write(json.dumps(out) + "\n")
                sys.stdout.flush()
                continue

            if method == "tools/list":
                try:
                    resp = proxy.get_headless().request("tools/list", {})
                    out = {"jsonrpc": "2.0", "id": req_id, "result": resp.get("result", {})}
                except Exception as exc:
                    out = {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32603, "message": str(exc)},
                    }
                sys.stdout.write(json.dumps(out) + "\n")
                sys.stdout.flush()
                continue

            if method == "tools/call":
                port = find_port()
                backend = None
                try:
                    if port is not None:
                        backend = proxy.get_bridge(port)
                    else:
                        backend = proxy.get_headless()
                    resp = backend.request("tools/call", msg.get("params", {}), timeout=600)
                    out = {"jsonrpc": "2.0", "id": req_id, "result": resp.get("result", {})}
                    if "error" in resp:
                        out = {"jsonrpc": "2.0", "id": req_id, "error": resp["error"]}
                except Exception as exc:
                    # If the bridge died, retry once headless.
                    if port is not None:
                        try:
                            resp = proxy.get_headless().request(
                                "tools/call", msg.get("params", {}), timeout=600
                            )
                            out = {
                                "jsonrpc": "2.0",
                                "id": req_id,
                                "result": resp.get("result", {}),
                            }
                            if "error" in resp:
                                out = {"jsonrpc": "2.0", "id": req_id, "error": resp["error"]}
                        except Exception as exc2:
                            out = {
                                "jsonrpc": "2.0",
                                "id": req_id,
                                "error": {"code": -32603, "message": str(exc2)},
                            }
                    else:
                        out = {
                            "jsonrpc": "2.0",
                            "id": req_id,
                            "error": {"code": -32603, "message": str(exc)},
                        }
                sys.stdout.write(json.dumps(out) + "\n")
                sys.stdout.flush()
                continue

            # Other requests: forward to headless.
            try:
                resp = proxy.get_headless().request(method, msg.get("params", {}))
                out = {"jsonrpc": "2.0", "id": req_id, "result": resp.get("result", {})}
                if "error" in resp:
                    out = {"jsonrpc": "2.0", "id": req_id, "error": resp["error"]}
            except Exception as exc:
                out = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32603, "message": str(exc)},
                }
            sys.stdout.write(json.dumps(out) + "\n")
            sys.stdout.flush()
    finally:
        proxy.close()


if __name__ == "__main__":
    main()
