"""Local account selection and Firefox proxy preferences."""
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
PREF = re.compile(r'^\s*user_pref\(("(?:[^"\\]|\\.)*"),\s*(.+?)\);\s*$')


def valid_name(name):
    if not isinstance(name, str) or not NAME.fullmatch(name) or name.lower() in {"default", "legacy"}:
        raise ValueError("account name must be 1–64 letters, digits, dots, underscores or hyphens; default is reserved")
    return name.lower()


def private_write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".muse-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(data)
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def proxy_value(value):
    if value == "direct":
        return value
    try:
        p = urlsplit(value)
        if (p.scheme in {"socks4", "socks4a", "socks5", "socks5h", "http", "https"}
                and p.hostname and p.port and p.path in {"", "/"} and not p.query
                and not p.fragment and not any(c.isspace() for c in value)):
            return value
    except ValueError:
        pass
    raise ValueError("use a proxy URL such as socks5h://127.0.0.1:1080, or direct")


def firefox_proxy(profile):
    profile = Path(profile)
    prefs = {}
    for name in ("prefs.js", "user.js"):
        try:
            lines = (profile / name).read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            continue
        for line in lines:
            m = PREF.match(line)
            if m:
                try:
                    key = json.loads(m[1])
                    if key.startswith("network.proxy."):
                        prefs[key.removeprefix("network.proxy.")] = json.loads(m[2])
                except ValueError:
                    continue
    mode = prefs.get("type", 5)
    if mode == 0:
        return "direct"
    if mode != 1:
        raise ValueError("Firefox uses system/PAC/auto-detect proxy; set an explicit SOCKS URL or direct")
    if prefs.get("socks"):
        version = prefs.get("socks_version", 5)
        if version not in (4, 5):
            raise ValueError("unsupported Firefox SOCKS version")
        remote = prefs.get("socks_remote_dns" if version == 5 else "socks4_remote_dns", version == 5)
        scheme = ("socks5h" if remote else "socks5") if version == 5 else ("socks4a" if remote else "socks4")
        host, port = prefs["socks"], prefs.get("socks_port", 0)
    else:
        prefix = "http" if prefs.get("share_proxy_settings") else "ssl"
        scheme, host, port = "http", prefs.get(prefix, ""), prefs.get(prefix + "_port", 0)
    if host and ":" in host and not host.startswith("["):
        host = f"[{host}]"
    return proxy_value(f"{scheme}://{host}:{port}")
