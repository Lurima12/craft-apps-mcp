#!/usr/bin/env python3
"""Lazy auto-open MCP proxy for the Craft Apps (Flatpak first).

MCP connection stays alive when the GUI is closed. On the first tool call, the
app is opened on the host, then the call is forwarded to the live window. Closing
or reopening the app later is handled on the next call without restarting the
MCP client (OpenCode).
"""
import json
import os
import re
import select
import shutil
import socket
import subprocess
import sys
import time

HOME = os.path.expanduser("~")

APPS = {
    "effectcraft": {
        "flatpak_id": "ai.storyteller.effectcraft",
        "cli": "effectcraft-cli",
        "binary": "effectcraft",
        "config_subdir": "config/effectcraft",
        "mode": "control",
        "token_env": "EFFECTCRAFT_CONTROL_TOKEN",
        "token_file": "control/{port}.token",
        "mcp_headless": ["mcp"],
        "mcp_live": ["mcp", "--bridge", "127.0.0.1:{port}"],
    },
    "figcraft": {
        "flatpak_id": "ai.storyteller.figcraft",
        "cli": "figcraft-cli",
        "binary": "figcraft",
        "config_subdir": "config/FigCraft",
        "mode": "control",
        "token_env": "FIGCRAFT_CONTROL_TOKEN",
        "token_file": "control/{port}.token",
        "mcp_headless": ["mcp", "--automation-read-root", HOME, "--automation-write-root", HOME],
        "mcp_live": ["mcp", "--attach", "127.0.0.1:{port}"],
    },
    "vectorcraft": {
        "flatpak_id": "ai.storyteller.vectorcraft",
        "cli": "vectorcraft-cli",
        "binary": "vectorcraft",
        "config_subdir": "config/vectorcraft",
        "mode": "agent_file",
        "connection_file": "agent-connection.json",
        "mcp_headless": ["mcp"],
        "mcp_live": ["mcp"],
    },
    "photocraft": {
        "flatpak_id": "ai.storyteller.photocraft",
        "cli": "photocraft-cli",
        "binary": "photocraft",
        "config_subdir": "config/photocraft",
        "mode": "agent_file",
        "connection_file": "agent-connection.json",
        "mcp_headless": ["mcp", "--automation-read-root", HOME, "--automation-write-root", HOME],
        "mcp_live": ["mcp", "--automation-read-root", HOME, "--automation-write-root", HOME],
    },
    "filmcraft": {
        "flatpak_id": "ai.storyteller.filmcraft",
        "cli": "filmcraft-cli",
        "binary": "filmcraft",
        "config_subdir": "data/filmcraft",
        "mode": "control",
        "token_env": "FILMCRAFT_CONTROL_TOKEN",
        "token_file_host": "~/.config/filmcraft/control-token",
        "mcp_headless": ["mcp"],
        "mcp_live": ["mcp", "--bridge", "127.0.0.1:{port}"],
        "launch_env": True,
    },
}


def log(app, msg):
    print(f"{app}-lazy-mcp: {msg}", file=sys.stderr, flush=True)


def app_config_dir(app, cfg):
    override = os.environ.get(f"CRAFT_{app.upper()}_CONFIG_DIR")
    if override:
        return os.path.expanduser(override)
    # Flatpak config dir first; native fallback under ~/.config
    fp = os.path.join(HOME, ".var/app", cfg["flatpak_id"], cfg["config_subdir"])
    if os.path.isdir(fp) or not shutil.which(cfg["binary"]):
        return fp
    native = os.path.join(HOME, ".config", cfg["config_subdir"].split("/", 1)[-1])
    return native


def flatpak_installed(app_id):
    if not shutil.which("flatpak"):
        return False
    try:
        return subprocess.run(
            ["flatpak", "info", app_id],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=8,
        ).returncode == 0
    except Exception:
        return False


def backend_kind(app, cfg):
    override = os.environ.get(f"CRAFT_{app.upper()}_CLI") or os.environ.get(f"{app.upper()}_CLI")
    if override:
        return "override", override
    backend = os.environ.get("CRAFT_BACKEND", "auto").lower()
    if backend in ("native", "deb", "rpm"):
        return "native", None
    if backend == "appimage":
        return "appimage", None
    if backend == "flatpak":
        return "flatpak", None
    if flatpak_installed(cfg["flatpak_id"]):
        return "flatpak", None
    if shutil.which(cfg["cli"]):
        return "native", None
    return "appimage", None


def appimage_path(app):
    return os.environ.get(f"CRAFT_{app.upper()}_APPIMAGE") or os.environ.get(f"{app.upper()}_APPIMAGE")


def app_running(cfg):
    binary = cfg["binary"]
    try:
        r = subprocess.run(["pgrep", "-x", binary], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if r.returncode == 0:
            return True
    except Exception:
        pass
    # Fallback: process args, excluding CLI helper processes
    try:
        out = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True, timeout=5).stdout
        for line in out.splitlines():
            if binary in line and "-cli" not in line and "bwrap" not in line and "/bin/sh" not in line:
                if "grep" in line:
                    continue
                return True
    except Exception:
        pass
    return False


def find_existing_port(app, cfg):
    """Find running app's --control port (non-zero) and verify with token if needed."""
    binary = cfg["binary"]
    try:
        out = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True, timeout=5).stdout
        for line in out.splitlines():
            if binary in line and "-cli" not in line:
                m = re.search(r"--control[= ](\d+)", line)
                if m and m.group(1) != "0":
                    port = int(m.group(1))
                    if control_token(app, cfg, port) is not None or cfg.get("launch_env"):
                        return port
    except Exception:
        pass
    # fallback via listening socket
    try:
        out = subprocess.run(["ss", "-tlpn"], capture_output=True, text=True, timeout=5).stdout
        for line in out.splitlines():
            if binary in line.lower():
                m = re.search(r":(\d+)\s", line)
                if m:
                    port = int(m.group(1))
                    if control_token(app, cfg, port) is not None or cfg.get("launch_env"):
                        return port
    except Exception:
        pass
    return None


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def port_open(port, timeout=0.3):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except Exception:
        return False


def read_token_file(path):
    try:
        tok = open(path).read().strip()
        if re.fullmatch(r"[0-9a-fA-F]{64}", tok):
            return tok
    except Exception:
        pass
    return None


def control_token(app, cfg, port):
    if cfg.get("token_file_host"):
        path = os.path.expanduser(cfg["token_file_host"])
        tok = read_token_file(path)
        if tok is None and not os.path.exists(path):
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                raw = os.urandom(32).hex()
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w") as f:
                    f.write(raw)
                tok = raw
            except Exception:
                pass
        return tok
    if cfg.get("token_file"):
        base = app_config_dir(app, cfg)
        path = os.path.join(base, cfg["token_file"].format(port=port))
        return read_token_file(path)
    return None


def token_for_app(app, cfg, port):
    if cfg.get("token_file_host"):
        path = os.path.expanduser(cfg["token_file_host"])
        tok = read_token_file(path)
        if tok is None:
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                raw = os.urandom(32).hex()
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w") as f:
                    f.write(raw)
                tok = raw
            except Exception:
                pass
        return tok
    if cfg.get("token_file"):
        base = app_config_dir(app, cfg)
        return read_token_file(os.path.join(base, cfg["token_file"].format(port=port)))
    return None


def wait_ready(app, cfg, port, start_time, timeout=25):
    deadline = time.time() + timeout
    conn_path = os.path.join(app_config_dir(app, cfg), cfg.get("connection_file", "agent-connection.json"))
    while time.time() < deadline:
        if cfg["mode"] == "control":
            if port and port_open(port):
                if cfg.get("token_file_host"):
                    return True
                tok = token_for_app(app, cfg, port)
                if tok:
                    return True
            if not cfg.get("token_file_host") and port is None:
                # discover published port from app args?
                p = find_existing_port(app, cfg)
                if p:
                    port = p
            if not app_running(cfg):
                time.sleep(0.2)
                continue
        else:
            # agent_file mode: wait for new connection file
            try:
                if os.path.exists(conn_path) and os.path.getmtime(conn_path) >= start_time - 1:
                    data = json.load(open(conn_path))
                    p = data.get("port")
                    if p and port_open(int(p)):
                        return True
            except Exception:
                pass
        time.sleep(0.25)
    return False


def ensure_agent_settings(app, cfg):
    """Make agent_file apps publish their live connection on launch.

    MCPB users do not run install.sh, so configure VectorCraft/PhotoCraft here
    (idempotent; preserves existing user values).
    """
    if cfg["mode"] != "agent_file":
        return
    if app == "vectorcraft":
        p = os.path.join(app_config_dir(app, cfg), "agents.json")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        data = {}
        if os.path.exists(p):
            try:
                data = json.load(open(p))
            except Exception:
                data = {}
        data.update({
            "connectAgents": True,
            "allowAgentControl": True,
            "controlPort": 0,
            "whenAppClosed": "launch",
        })
        with open(p, "w") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        os.chmod(p, 0o600)
    elif app == "photocraft":
        p = os.path.join(app_config_dir(app, cfg), "config.toml")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if not os.path.exists(p):
            with open(p, "w") as f:
                f.write('[integrations]\nallowAgentControl = true\nconnectAgents = true\ncontrolPort = 0\nwhenAppClosed = "launch"\n')
        else:
            s = open(p).read()
            if "[integrations]" in s:
                block = re.search(r'(?ms)^\[integrations\]\n(.*?)(?=^\[|\Z)', s)
                body = block.group(1) if block else ""
                need = []
                for key, val in [("allowAgentControl", "true"), ("connectAgents", "true"), ("controlPort", "0"), ("whenAppClosed", '"launch"')]:
                    if re.search(rf'(?m)^{key}\s*=', body):
                        body = re.sub(rf'(?m)^{key}\s*=.*$', f'{key} = {val}', body)
                    else:
                        need.append(f'{key} = {val}')
                body = body.rstrip()
                if need:
                    body += "\n" + "\n".join(need)
                body += "\n"
                s = s[:block.start()] + "[integrations]\n" + body + s[block.end():]
            else:
                s = s.rstrip() + '\n\n[integrations]\nallowAgentControl = true\nconnectAgents = true\ncontrolPort = 0\nwhenAppClosed = "launch"\n'
            with open(p, "w") as f:
                f.write(s)


def ensure_app(app, cfg, state):
    """Ensure GUI app is running with a usable live channel. Returns port or True."""
    ensure_agent_settings(app, cfg)
    if cfg["mode"] == "control":
        port = find_existing_port(app, cfg)
        if port and app_running(cfg):
            state["port"] = port
            return port
        port = free_port()
        kind, override = backend_kind(app, cfg)
        launch = []
        if kind in ("flatpak",):
            launch = ["flatpak", "run"]
            if cfg.get("launch_env"):
                env_tok = token_for_app(app, cfg, port)
                if env_tok:
                    launch.append(f"--env={cfg['token_env']}={env_tok}")
            launch += [cfg["flatpak_id"], "--control", str(port)]
        elif kind == "native":
            b = shutil.which(cfg["binary"])
            if not b:
                raise RuntimeError(f"{cfg['binary']} not found in PATH")
            launch = [b, "--control", str(port)]
        elif kind == "appimage":
            ai = appimage_path(app)
            if not ai or not os.access(ai, os.X_OK):
                raise RuntimeError(f"set CRAFT_{app.upper()}_APPIMAGE to executable AppImage")
            launch = [ai, "--control", str(port)]
        elif kind == "override":
            raise RuntimeError("CRAFT_<APP>_CLI override cannot launch the GUI app")
        start = time.time()
        env = os.environ.copy()
        if cfg.get("launch_env"):
            t = token_for_app(app, cfg, port)
            if t:
                env[cfg["token_env"]] = t
        subprocess.Popen(
            launch,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            env=env,
        )
        if wait_ready(app, cfg, port, start, timeout=30):
            state["port"] = port
            return port
        raise RuntimeError(f"{app} did not open in control mode within 30s")

    # agent_file mode (VectorCraft / PhotoCraft)
    conn_path = os.path.join(app_config_dir(app, cfg), cfg.get("connection_file", "agent-connection.json"))
    if app_running(cfg):
        try:
            data = json.load(open(conn_path))
            p = int(data.get("port"))
            if port_open(p):
                return True
        except Exception:
            pass
    kind, override = backend_kind(app, cfg)
    if kind == "flatpak":
        launch = ["flatpak", "run", cfg["flatpak_id"]]
    elif kind == "native":
        b = shutil.which(cfg["binary"])
        if not b:
            raise RuntimeError(f"{cfg['binary']} not found in PATH")
        launch = [b]
    elif kind == "appimage":
        ai = appimage_path(app)
        if not ai or not os.access(ai, os.X_OK):
            raise RuntimeError(f"set CRAFT_{app.upper()}_APPIMAGE to executable AppImage")
        launch = [ai]
    else:
        raise RuntimeError("CRAFT_<APP>_CLI override cannot launch the GUI app")
    start = time.time()
    subprocess.Popen(
        launch,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        env=os.environ.copy(),
    )
    if wait_ready(app, cfg, None, start, timeout=30):
        return True
    raise RuntimeError(f"{app} did not open and publish its agent connection within 30s")


def build_cli_command(app, cfg, port=None, tok=None, live=False):
    kind, override = backend_kind(app, cfg)
    if live and port:
        mcp_args = [a.format(port=port) for a in cfg["mcp_live"]]
    elif live and cfg["mode"] == "agent_file":
        mcp_args = list(cfg["mcp_live"])
    else:
        mcp_args = list(cfg["mcp_headless"])
    extra_env = {}
    if cfg.get("token_env") and tok:
        extra_env[cfg["token_env"]] = tok
    env = os.environ.copy()
    env.update(extra_env)
    if kind == "override":
        return [override] + mcp_args, env
    if kind == "native":
        cli = shutil.which(cfg["cli"])
        if not cli:
            raise RuntimeError(f"{cfg['cli']} not found in PATH")
        return [cli] + mcp_args, env
    if kind == "appimage":
        ai = appimage_path(app)
        if not ai or not os.access(ai, os.X_OK):
            raise RuntimeError(f"set CRAFT_{app.upper()}_APPIMAGE to executable AppImage")
        return [ai] + mcp_args, env
    # flatpak
    cmd = ["flatpak", "run"]
    for k, v in extra_env.items():
        cmd.append(f"--env={k}={v}")
    cmd += ["--command=" + cfg["cli"], cfg["flatpak_id"]] + mcp_args
    return cmd, env


class Backend:
    def __init__(self, app, cfg, port=None, tok=None, live=False):
        cmd, env = build_cli_command(app, cfg, port, tok, live=live)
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
        self.init_result = {}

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
        self._write({
            "jsonrpc": "2.0",
            "id": req_id,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "craft-lazy-mcp", "version": "1.0"},
            },
        })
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
        self._write({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}})
        return self._read_response(req_id, timeout=timeout)


class Proxy:
    def __init__(self, app, cfg):
        self.app = app
        self.cfg = cfg
        self.headless = None
        self.live = None
        self.live_key = None
        self.state = {}

    def get_headless(self):
        if self.headless is None or not self.headless.alive():
            self.headless = Backend(self.app, self.cfg)  # no port -> plain mcp headless
        return self.headless

    def get_live(self):
        ensure_app(self.app, self.cfg, self.state)
        if self.cfg["mode"] == "control":
            port = self.state.get("port") or find_existing_port(self.app, self.cfg)
            tok = token_for_app(self.app, self.cfg, port)
            key = ("control", port)
            if self.live is None or self.live_key != key or not self.live.alive():
                if self.live is not None:
                    self.live.close()
                self.live = Backend(self.app, self.cfg, port, tok, live=True)
                self.live_key = key
            return self.live
        # agent_file: persistent plain mcp backend attaches to open window per call
        if self.live is None or not self.live.alive():
            self.live = Backend(self.app, self.cfg, live=True)
        return self.live

    def close(self):
        for b in (self.headless, self.live):
            if b is not None:
                b.close()


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in APPS:
        print("usage: craft-lazy-mcp.py <effectcraft|figcraft|filmcraft|photocraft|vectorcraft>", file=sys.stderr)
        return 2
    app = sys.argv[1]
    cfg = APPS[app]
    os.environ["_CRAFT_APP"] = app
    proxy = Proxy(app, cfg)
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
                    b = proxy.get_headless()
                    b.initialize()
                    out = {"jsonrpc": "2.0", "id": req_id, "result": b.init_result}
                except Exception as exc:
                    out = {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32603, "message": str(exc)}}
                sys.stdout.write(json.dumps(out) + "\n")
                sys.stdout.flush()
                continue

            if is_notification:
                continue

            if method == "ping":
                sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": req_id, "result": {}}) + "\n")
                sys.stdout.flush()
                continue

            if method == "server/discover":
                out = {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": "Method not found"}}
                sys.stdout.write(json.dumps(out) + "\n")
                sys.stdout.flush()
                continue

            if method == "tools/list":
                try:
                    resp = proxy.get_headless().request("tools/list", {})
                    out = {"jsonrpc": "2.0", "id": req_id, "result": resp.get("result", {})}
                except Exception as exc:
                    out = {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32603, "message": str(exc)}}
                sys.stdout.write(json.dumps(out) + "\n")
                sys.stdout.flush()
                continue

            if method == "tools/call":
                try:
                    resp = proxy.get_live().request("tools/call", msg.get("params", {}), timeout=600)
                    out = {"jsonrpc": "2.0", "id": req_id, "result": resp.get("result", {})}
                    if "error" in resp:
                        out = {"jsonrpc": "2.0", "id": req_id, "error": resp["error"]}
                except Exception as exc:
                    out = {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32603, "message": str(exc)}}
                sys.stdout.write(json.dumps(out) + "\n")
                sys.stdout.flush()
                continue

            try:
                resp = proxy.get_headless().request(method, msg.get("params", {}))
                out = {"jsonrpc": "2.0", "id": req_id, "result": resp.get("result", {})}
                if "error" in resp:
                    out = {"jsonrpc": "2.0", "id": req_id, "error": resp["error"]}
            except Exception as exc:
                out = {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32603, "message": str(exc)}}
            sys.stdout.write(json.dumps(out) + "\n")
            sys.stdout.flush()
    finally:
        proxy.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
