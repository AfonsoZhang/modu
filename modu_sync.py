# MIT License
#
# Copyright (c) 2026 Modu contributors
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""Modu local runtime sync. Requires Python 3.11+. Only serves the adjacent Modu.html."""
import argparse
import copy
import errno
import hashlib
import http.client
from concurrent.futures import ThreadPoolExecutor
import json
import os
import plistlib
from pathlib import Path
import re
import secrets
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MISSING = "absent"
LIMIT = 16 * 1024 * 1024
MARK = ".modu-disabled"
JSON_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|//[^\r\n]*|/\*[\s\S]*?\*/')
TABLE = re.compile(r"""^\s*\[\s*mcp_servers\s*\.\s*("(?:\\.|[^"\\])*"|'[^']*'|[A-Za-z0-9_-]+)\s*(?:\.|\])""")
NAMES = {
    "codex": "Codex Desktop", "opencode": "OpenCode Desktop", "workbuddy": "WorkBuddy",
    "antigravity": "Antigravity App", "zcode": "ZCode", "deepseek": "DeepSeek Harness Desktop",
    "claude-desktop": "Claude Desktop", "cline-desktop": "Cline Desktop",
}
RETIRED = {"claude", "gemini", "copilot", "vscode", "cline", "kimi", "kimi-code", "qwen", "openclaw",
           "hermes", "codebuddy", "cursor", "kiro", "windsurf", "zed", "jetbrains", "antigravity-ide"}
IDE_NAMES = {"vscode","visualstudiocode","visualstudio","cursor","kiro","windsurf","zed","jetbrains","intellijidea","antigravityide"}

def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)

def digest(value):
    return hashlib.sha256(value).hexdigest()

def mask_jsonc(raw):
    masked = JSON_TOKEN.sub(lambda m: m[0] if m[0][0]=='"' else re.sub(r"[^\r\n]", " ", m[0]), raw)
    # A comma followed by a closing delimiter cannot be removed from inside a string.
    return re.sub(r'"(?:\\.|[^"\\])*"|,(?=\s*[}\]])', lambda m: " " if m[0]=="," else m[0], masked)

def parse_json(raw):
    def pairs(ps):
        obj = dict(ps)
        if len(ps) != len(obj):
            raise ValueError("配置含重复键，请先核对原文件")
        return obj
    return json.loads(mask_jsonc(raw), object_pairs_hook=pairs)

def members(mask, start):
    decoder = json.JSONDecoder()
    at = start + 1
    result = {}
    while True:
        at += len(mask[at:]) - len(mask[at:].lstrip())
        if mask[at] == "}":
            return result, at
        key, end = decoder.raw_decode(mask, at)
        value_at = mask.index(":", end) + 1
        value_at += len(mask[value_at:]) - len(mask[value_at:].lstrip())
        _, end = decoder.raw_decode(mask, value_at)
        result[key] = (at, value_at, end)
        at = end + len(mask[end:]) - len(mask[end:].lstrip())
        if mask[at] == "}":
            return result, at
        if mask[at] != ",":
            raise ValueError("JSON 成员分隔符无效")
        at += 1

def patch_json(raw, path, value):
    mask = mask_jsonc(raw)
    at = len(mask) - len(mask.lstrip())
    for index, key in enumerate(path):
        fields, close = members(mask, at)
        if key not in fields:
            if value is None:
                return raw
            for label in reversed(path[index+1:]):
                value = {label: value}
            text = json.dumps(key, ensure_ascii=False) + ": " + json.dumps(value, ensure_ascii=False, indent=2)
            # Insert before the first member, leaving JSONC trailing commas intact.
            insert = at + 1
            return raw[:insert] + "\n" + text + ("," if fields else "") + "\n" + raw[insert:]
        begin, at, end = fields[key]
        if index == len(path)-1:
            if value is not None:
                return raw[:at] + json.dumps(value, ensure_ascii=False, indent=2) + raw[end:]
            others = list(fields)
            position = others.index(key)
            if position+1 < len(others):
                return raw[:begin] + raw[fields[others[position+1]][0]:]
            if position:
                return raw[:fields[others[position-1]][2]] + raw[close:]
            return raw[:begin] + raw[close:]

def toml_value(value):
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (bool, int, float)):
        return canonical(value)
    if isinstance(value, list):
        return "[" + ", ".join(map(toml_value, value)) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(toml_value(k)+" = "+toml_value(v) for k,v in value.items()) + "}"
    raise ValueError("无法无损表示此 TOML 值")

def patch_toml(raw, key, value):
    original = tomllib.loads(raw)
    expected = copy.deepcopy(original)
    expected.setdefault("mcp_servers", {})[key] = value
    kept, removing = [], False
    for line in raw.splitlines(keepends=True):
        if re.match(r"^\s*\[\[?[\w\"']", line):
            removing = False
            match = TABLE.match(line)
            if match:
                token = match[1]
                parsed = tomllib.loads(token+" = 1")
                removing = next(iter(parsed)) == key
        if not removing:
            kept.append(line)
    new = "".join(kept).rstrip() + "\n\n[mcp_servers."+toml_value(key)+"]\n"
    new += "".join(toml_value(k)+" = "+toml_value(v)+"\n" for k,v in value.items())
    if tomllib.loads(new) != expected:
        raise ValueError("此 TOML 使用内联或复杂表结构，已保留原文件")
    return new

def locations(home, overrides=None):
    env = overrides if overrides is not None else os.environ
    if sys.platform == "win32":
        appdata = Path(env.get("APPDATA") or home/"AppData"/"Roaming")
        data = Path(env.get("LOCALAPPDATA") or home/"AppData"/"Local")
    elif sys.platform == "darwin":
        appdata = data = home/"Library"/"Application Support"
    else:
        appdata = Path(env.get("XDG_CONFIG_HOME") or home/".config")
        data = Path(env.get("XDG_DATA_HOME") or home/".local"/"share")
    specs = {}
    def add(key, root, config, fmt, dirs, markers):
        specs[key] = {"root":root, "config":config, "format":fmt, "dirs":dirs, "markers":markers}

    codex = Path(env.get("CODEX_HOME") or home/".codex")
    add("codex", codex, codex/"config.toml", "toml",
        {},
        [codex/".codex-global-state.json", appdata/"Codex"])
    oc = Path(env.get("XDG_CONFIG_HOME") or home/".config")/"opencode"
    oc_config = Path(env["OPENCODE_CONFIG"]) if env.get("OPENCODE_CONFIG") else oc/("opencode.jsonc" if (oc/"opencode.jsonc").exists() else "opencode.json")
    add("opencode", oc, oc_config, "open", {"plugins":oc/"plugins"},
        [appdata/"ai.opencode.desktop", data/"ai.opencode.desktop"])
    work = home/".workbuddy"
    add("workbuddy", work, work/"mcp.json", "json", {}, [work, appdata/"WorkBuddy"])
    ag = home/".gemini"/"config"
    add("antigravity", ag, ag/"mcp_config.json", "disabled-json", {"plugins":ag/"plugins"},
        [home/".gemini"/"antigravity"])
    zcode = home/".zcode"
    add("zcode", zcode, zcode/"cli"/"config.json", "zcode", {}, [appdata/"ZCode"])
    specs["zcode"]["fallback"] = home/".agents"/"mcp.json"
    dsh = Path(env.get("DSH_HOME") or home/".dsh")
    desktop = dsh/"profiles"/"desktop"
    add("deepseek", dsh, desktop/"cordis.patch.yml", "dsh", {}, [desktop/"package.json"])
    cline = Path(env.get("CLINE_DATA_DIR") or home/".cline"/"data")
    cline_cfg = Path(env.get("CLINE_MCP_SETTINGS_PATH") or cline/"settings"/"cline_mcp_settings.json")
    add("cline-desktop", cline, cline_cfg, "disabled-json", {}, [appdata/"bot.cline.app", data/"bot.cline.app"])
    claude = appdata/"Claude"
    cfg = claude/"claude_desktop_config.json"
    add("claude-desktop", claude, cfg, "json", {}, [cfg, claude/"Preferences"])
    if sys.platform == "win32":
        # A packaged caller can see a virtualized LOCALAPPDATA. Claude keeps its profile outside it.
        local_roots = list(dict.fromkeys([data, home/"AppData"/"Local"]))
        families = ("claude_pzs8sxrjxfjjc", "anthropicpbc.claude_fnn82j28hfe8t")
        profiles = [root/"Claude-Data"/family for root in local_roots for family in families]
        profiles.extend(root/"Packages"/family/"LocalCache"/"Roaming"/"Claude" for root in local_roots for family in families)
        specs["claude-desktop"]["profiles"] = [*profiles, claude]
    names = {"codex":"Codex", "opencode":"OpenCode", "workbuddy":"WorkBuddy", "zcode":"ZCode",
             "deepseek":"DeepSeek Harness", "cline-desktop":"Cline", "claude-desktop":"Claude"}
    for rt, name in names.items():
        if sys.platform == "win32":
            roots = [data/"Programs", home/"AppData"/"Local"/"Programs", data]
            roots.extend(Path(env[k]) for k in ("ProgramFiles","ProgramFiles(x86)") if env.get(k))
            paths = [root/name/(name+".exe") for root in roots]
        elif sys.platform == "darwin":
            paths = [root/(name+".app")/"Contents"/"Info.plist" for root in (home/"Applications",Path("/Applications"))]
        else:
            roots = [data, *(Path(p) for p in (env.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":") if p)]
            filenames = {name+".desktop", name.lower()+".desktop"}
            if rt in ("cline-desktop","opencode"):
                filenames.add(("bot.cline.app" if rt=="cline-desktop" else "ai.opencode.desktop")+".desktop")
            paths = [root/"applications"/filename for root in roots for filename in sorted(filenames)]
        specs[rt]["app_paths"] = list(dict.fromkeys(paths))
    return specs

# Match native Start menu identities. Browser shortcuts and generic executable names are ambiguous.
WINDOWS_APP_IDS = {"codex":"OpenAI.Codex_2p2nqsd0c76g0!App", "claude-desktop":"Claude_pzs8sxrjxfjjc!Claude",
                   "cline-desktop":"bot.cline.app", "opencode":"ai.opencode.desktop", "deepseek":"com.deepseek.dsh",
                   "workbuddy":"WorkBuddy.WorkBuddy", "zcode":"dev.zcode.app", "antigravity":"electron.app.Antigravity"}

def windows_start_apps():
    exe = Path(os.environ.get("SystemRoot","C:/Windows"))/"System32/WindowsPowerShell/v1.0/powershell.exe"
    command = "Get-StartApps -ErrorAction Stop | Select-Object -ExpandProperty AppID"
    result = subprocess.run([str(exe),"-NoProfile","-NonInteractive","-Command",command], check=True,
                            capture_output=True, timeout=12, creationflags=subprocess.CREATE_NO_WINDOW)
    return set(result.stdout.decode("utf-8",errors="replace").lower().splitlines())

def first_marker(paths, files_only=False):
    limited = False
    for path in paths:
        if path is None:
            continue
        try:
            mode = path.stat().st_mode
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError:
            limited = True
            continue
        if stat.S_ISREG(mode) or (not files_only and stat.S_ISDIR(mode)):
            return str(path), limited
    return None, limited

def active_spec(spec):
    """Resolve moved Claude profiles again on refresh, without creating directories."""
    for root in spec.get("profiles", ()):
        cfg = root/"claude_desktop_config.json"
        markers = [cfg, root/"Preferences"]
        found, limited = first_marker(markers, files_only=True)
        if found or limited:
            return {**spec, "root":root, "config":cfg, "markers":markers}
    return spec

def profile_marker(spec):
    return first_marker(spec.get("markers",[spec["root"],spec["config"]]))

DSH_PLUGIN = "@deepseek-ai/dsh-mcp-manager/server"
DSH_NAME = re.compile(r"[A-Za-z0-9_-]{1,32}")

def dsh_servers(raw):
    if not raw:
        return {}
    patches = json.loads(raw)
    if (not isinstance(patches,list) or len(patches)!=1 or not isinstance(patches[0],dict)
            or set(patches[0])!={"insert"} or not isinstance(patches[0]["insert"],list)):
        raise ValueError("无法识别 Modu 的 DeepSeek MCP 补丁，已保留原文件")
    servers = {}
    for row in patches[0]["insert"]:
        if not isinstance(row,dict) or set(row)-{"id","name","config","disabled"} or not isinstance(row.get("config"),dict):
            raise ValueError("补丁含其他 Cordis 配置，请在 Harness 管理")
        conf = row["config"].copy()
        name = conf.pop("serverName", None)
        if (not isinstance(name,str) or not DSH_NAME.fullmatch(name) or name in servers or row.get("name")!=DSH_PLUGIN
                or row.get("id")!="modu-mcp-"+name or "disabled" in conf or not isinstance(row.get("disabled",False),bool)):
            raise ValueError("补丁含外部或重复的插件配置")
        servers[name] = {**conf, "disabled":row.get("disabled",False)}
    return servers

def dsh_patch(servers):
    rows = []
    for name, entry in servers.items():
        conf = entry.copy()
        disabled = conf.pop("disabled",False)
        if not DSH_NAME.fullmatch(name) or "serverName" in conf or "enabled" in conf:
            raise ValueError("DeepSeek 服务名称或配置字段无效")
        rows.append({"id":"modu-mcp-"+name, "name":DSH_PLUGIN, "disabled":disabled, "config":{"serverName":name, **conf}})
    return json.dumps([{"insert":rows}],ensure_ascii=False,indent=2)+"\n"

DSH_BEGIN = "# >>> Modu desktop MCP"
DSH_END = "# <<< Modu desktop MCP"

def desktop_patch_parts(raw):
    """Keep the user's patch text intact. Modu owns just one trailing sequence item."""
    lines = raw.splitlines(keepends=True)
    begins = [i for i,line in enumerate(lines) if line.rstrip("\r\n")==DSH_BEGIN]
    ends = [i for i,line in enumerate(lines) if line.rstrip("\r\n")==DSH_END]
    owned = {}
    if begins or ends:
        if len(begins)!=1 or len(ends)!=1 or ends[0]!=begins[0]+2 or any(l.strip() for l in lines[ends[0]+1:]):
            raise ValueError("DeepSeek 桌面配置中的 Modu 区块已变化，请核对原文件")
        item = lines[begins[0]+1]
        if not item.startswith("- "):
            raise ValueError("DeepSeek 桌面 MCP 条目格式无效")
        owned = dsh_servers("["+item[2:].strip()+"]")
        lines = lines[:begins[0]]
    external = "".join(lines)
    reserved = set()
    if "modu-mcp-" in external:
        raise ValueError("发现由其他工具重写的 Modu 条目，请在桌面端核对")
    if external.strip() and external.strip()!="[]":
        # Append only to a block-style sequence. Other YAML layouts remain untouched.
        if not any(line.startswith("- ") for line in lines):
            raise ValueError("DeepSeek 桌面配置未使用受支持的 YAML 列表格式")
        try:
            import yaml
        except ImportError as err:
            raise ValueError("读取现有 DeepSeek 桌面 YAML 需要 PyYAML，请运行 python -m pip install PyYAML") from err
        try:
            items = yaml.safe_load(external)
        except yaml.YAMLError as err:
            raise ValueError("DeepSeek 桌面配置无法解析") from err
        if not isinstance(items,list) or not all(isinstance(i,dict) for i in items) or any(line.strip()=="..." for line in lines):
            raise ValueError("无法安全扩展 DeepSeek 桌面配置")
        stack = list(items)
        visited = set()
        while stack:
            node = stack.pop()
            if id(node) in visited:
                continue
            visited.add(id(node))
            if isinstance(node,list):
                stack.extend(node)
            elif isinstance(node,dict):
                if isinstance(node.get("serverName"),str):
                    reserved.add(node["serverName"])
                if isinstance(node.get("servers"),dict):
                    reserved.update(node["servers"])
                stack.extend(node.values())
    if reserved.intersection(owned):
        raise ValueError("DeepSeek 桌面配置含同名 MCP 服务，请核对")
    return external, owned, reserved

def desktop_patch(raw, servers):
    external, _, reserved = desktop_patch_parts(raw)
    if reserved.intersection(servers):
        raise ValueError("DeepSeek 桌面端已有同名 MCP 服务")
    if external.strip()=="[]":
        external = ""
    if external and not external.endswith("\n"):
        external += "\n"
    item = json.loads(dsh_patch(servers))[0]
    return external + DSH_BEGIN+"\n- "+canonical(item)+"\n"+DSH_END+"\n"

def load_config(spec):
    path = spec["config"]
    data = path.read_bytes() if path.exists() else b""
    if len(data)>LIMIT:
        raise ValueError("配置文件超过 16 MB")
    raw = data.decode("utf-8-sig")
    fmt = spec["format"]
    if fmt=="dsh":
        _, servers, reserved = desktop_patch_parts(raw)
        return {"reserved":reserved,"raw":raw,"doc":servers,"fmt":fmt,"prefix":[],"servers":servers,"sig":digest(data),"bom":data.startswith(b"\xef\xbb\xbf")}
    doc = tomllib.loads(raw) if fmt=="toml" else parse_json(raw or "{}")
    if not isinstance(doc, dict):
        raise ValueError("配置根节点必须为对象")
    if fmt=="zcode":
        prefix = ["mcp","servers"]
    elif fmt=="open":
        block = doc.get("mcp", {})
        if not isinstance(block, dict):
            raise ValueError("无法识别 MCP 配置结构")
        legacy = "servers" not in block and bool(block) and all(isinstance(v,dict) and ("type" in v or "enabled" in v) for v in block.values())
        prefix = ["mcp"] if legacy else ["mcp","servers"]
        fmt = "open1" if legacy else "open2"
    else:
        prefix = ["mcp_servers" if fmt=="toml" else "mcpServers"]
    servers = doc
    for part in prefix:
        servers = servers.get(part,{})
        if not isinstance(servers,dict):
            raise ValueError("MCP 服务列表必须为对象")
    if fmt=="zcode" and not servers:
        fallback = spec["fallback"]
        shared = load_config({"config":fallback, "format":"json"})
        if shared["servers"]:
            return {**shared, "fmt":fmt, "readOnly":"当前使用共享 MCP 配置，请在 ZCode 设置中迁移到用户配置后再写入。", "source":str(fallback)}
    return {"raw":raw,"doc":doc,"fmt":fmt,"prefix":prefix,"servers":servers,"sig":digest(data),"bom":data.startswith(b"\xef\xbb\xbf")}

def state_field(fmt):
    return {"toml":"enabled","open1":"enabled","zcode":"enabled","open2":"disabled","disabled-json":"disabled","dsh":"disabled"}.get(fmt)

def mcp_row(key, value, fmt):
    conf = copy.deepcopy(value)
    field = state_field(fmt)
    enabled = True
    if field and field in conf:
        flag = conf.pop(field)
        if not isinstance(flag,bool):
            raise ValueError("服务启停字段无效")
        enabled = not flag if field=="disabled" else flag
    rev = digest(canonical([conf,enabled]).encode())
    return {"key":key,"type":"MCP","name":key,"enabled":enabled,"config":conf,"rev":rev}

def safe_file(path):
    return path.is_file() and not path.is_symlink() and not getattr(path,"is_junction",lambda:False)()

def plugin_registry(path):
    if not path.exists():
        return {}
    if path.stat().st_size > LIMIT:
        raise ValueError("插件索引过大")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("插件索引格式无效")
    return data

def plugin_row(key, name, enabled):
    identity = "plugins/" + key
    row = {"key":identity, "path":identity, "type":"Plugin", "name":name, "enabled":enabled is True,
           "rev":digest(canonical([key,enabled]).encode())}
    if not isinstance(enabled, bool):
        row["enabledKnown"] = False
    return row

def zcode_plugins(spec):
    """ZCode's official cache also contains preloads with no user registration."""
    root = spec["root"] / "cli" / "plugins"
    records = plugin_registry(root / "installed_plugins.json").get("plugins", [])
    if not isinstance(records, list):
        raise ValueError("ZCode 安装记录格式无效")
    if not records:
        return []
    settings = plugin_registry(spec["config"]).get("plugins", {})
    enabled = settings.get("enabledPlugins", {})
    suppressed = settings.get("suppressedBuiltins", [])
    cache = (root / "cache").resolve()
    rows = {}
    for item in records:
        if not isinstance(item, dict) or item.get("scope") != "user" or host_mcp(item):
            continue
        key, location = item.get("id"), item.get("installPath")
        if (not isinstance(key, str) or not re.fullmatch(r"[\w-][\w.-]*@[\w-][\w.-]*", key)
                or key in suppressed or not isinstance(location, str)):
            continue
        name, market = key.split("@")
        package = Path(location)
        if (item.get("name") != name or not package.is_absolute()
                or not package.is_relative_to(root / "cache" / market / name)
                or not package.resolve().is_relative_to(cache / market / name)):
            continue
        for folder in (".zcode-plugin", ".claude-plugin", ".codex-plugin"):
            path = package / folder / "plugin.json"
            if not safe_file(path) or not path.resolve().is_relative_to(package.resolve()):
                continue
            manifest = plugin_registry(path)
            if manifest.get("name") == name and not host_mcp(manifest):
                rows[key] = plugin_row(key, name, enabled.get(key) is True)
            break
    return list(rows.values())

def deepseek_plugins(spec):
    """Only explicit desktop dependencies with DSH bundle metadata are user plugins."""
    profile = spec["config"].parent
    package = plugin_registry(profile / "package.json")
    dependencies = package.get("dependencies", {})
    bundles = package.get("dsh", {}).get("profile", {}).get("bundles", [])
    if not isinstance(dependencies, dict) or not isinstance(bundles, list):
        raise ValueError("DeepSeek 桌面插件索引格式无效")
    modules = profile / "node_modules"
    rows = []
    for name, version in dependencies.items():
        if (name in {"@deepseek-ai/dsh-base", "@deepseek-ai/dsh-web-app"}
                or not isinstance(version, str) or not version
                or not re.fullmatch(r"(?:@[\w-][\w.-]*/)?[\w-][\w.-]*", name)):
            continue
        path = modules / name / "package.json"
        if not safe_file(path) or not path.resolve().is_relative_to(modules.resolve()):
            continue
        manifest = plugin_registry(path)
        if manifest.get("name") != name or host_mcp(manifest):
            continue
        patch = manifest.get("dsh", {}).get("bundle", {}).get("patch")
        patches = patch if isinstance(patch, list) else [patch]
        if patches and all(isinstance(p, str) and p.strip() for p in patches):
            rows.append(plugin_row(name, name, name in bundles))
    return rows

PLUGIN_REGISTRIES = {"codex","workbuddy","zcode","deepseek"}

def has_plugin_inventory(rt, spec):
    return rt in PLUGIN_REGISTRIES or bool(spec["dirs"].get("plugins"))

def codex_remote_plugins(spec):
    """Require a Codex remote installation marker and its local package, never a bare cache."""
    market = "openai-curated-remote"
    defaults = {"openai-templates", "pages", "plugin-management", "sites",
                "video-tool", "visualize", "work-pets"}
    rows, excluded = [], []

    def local(path, directory=False):
        # Exclude junctions on Windows including Python 3.11, before following a parent.
        if not path.exists() or path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0) & 0x400:
            return False
        return path.is_dir() if directory else safe_file(path)

    def metadata(path):
        if not local(path):
            return {}
        try:
            return plugin_registry(path)
        except ValueError:
            return {}  # Ignore a partially extracted version, not its installed siblings.

    def builtin(data):
        return host_mcp(data) or data.get("installation_policy") == "INSTALLED_BY_DEFAULT"

    def matches_app(version, manifest, slug, remote_id):
        if remote_id.startswith("Plugin_"):
            # A standalone marketplace plugin can contain skills without an app connector.
            return not manifest.get("apps")
        if manifest.get("apps") != "./.app.json":
            return False
        apps = metadata(version / ".app.json").get("apps")
        app = apps.get(slug) if isinstance(apps, dict) else None
        if not isinstance(app, dict) or builtin(app):
            return False
        app_id = app.get("id")
        if not isinstance(app_id, str):
            return False
        if remote_id.startswith("plugin_asdk_app_"):
            return slug == "app-" + remote_id[-32:] and remote_id == "plugin_" + app_id
        # First-party package and connector identities use different namespaces.
        if not re.fullmatch(r"connector_[a-f0-9]{32}", app_id):
            return False
        return remote_id.startswith("plugin_connector_1p_") or remote_id == "plugin_" + app_id

    root = spec["root"]
    for part in ("plugins", "cache", market):
        root = root / part
        if not local(root, directory=True):
            return rows, excluded
    for package in sorted(root.iterdir()):
        slug = package.name
        if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]*", slug) or not local(package, directory=True):
            continue
        marker = metadata(package / ".codex-remote-plugin-install.json")
        remote_id = marker.get("remote_plugin_id")
        if (type(marker.get("schema_version")) is not int or marker["schema_version"] != 1
                or not isinstance(remote_id, str)
                or not re.fullmatch(r"(?:plugin_(?:connector_(?:1p_)?|asdk_app_)|Plugin_)[a-f0-9]{32}", remote_id)):
            continue
        key = slug + "@" + market
        if slug in defaults or builtin(marker):
            excluded.append("plugins/" + key)
            continue
        for version in sorted(package.iterdir(), reverse=True):
            folder = version / ".codex-plugin"
            if (not re.fullmatch(r"\d+(?:\.\d+)+(?:[-+][\w.+-]+)?", version.name)
                    or not local(version, directory=True) or not local(folder, directory=True)):
                continue
            manifest = metadata(folder / "plugin.json")
            if manifest.get("name") != slug or manifest.get("version") != version.name:
                continue
            if builtin(manifest):
                excluded.append("plugins/" + key)
                break
            if not matches_app(version, manifest, slug, remote_id):
                continue
            interface = manifest.get("interface")
            name = interface.get("displayName") if isinstance(interface, dict) else None
            if not isinstance(name, str) or not name.strip() or not name.isprintable() or len(name) > 150:
                name = slug
            row = plugin_row(key, name.strip(), None)
            row["sourceMarket"] = market
            rows.append(row)
            break
    return rows, excluded


def workbuddy_account_flags(root):
    """Compare flags without reading identity values or assuming which account is active."""
    directory = root / "plugin-account-state"
    flags = {}
    if not directory.is_dir() or directory.is_symlink() or directory.resolve().parent != root.resolve():
        return flags
    for file in directory.glob("*.json"):
        if not safe_file(file) or file.resolve().parent != directory.resolve():
            continue
        try:
            entries = plugin_registry(file).get("plugins", {})
        except (ValueError, OSError):
            continue
        if isinstance(entries, dict):
            for key, item in entries.items():
                if isinstance(item, dict) and isinstance(item.get("enabled"), bool):
                    flags.setdefault(key, set()).add(item["enabled"])
    return flags


def registered_plugins(rt, spec, config):
    """Match user registrations with installed manifests; a cached version alone is insufficient."""
    if rt == "zcode":
        return zcode_plugins(spec)
    if rt == "deepseek":
        return deepseek_plugins(spec)
    root = spec["root"] / "plugins"
    cache = root / "cache"
    if not cache.is_dir():
        return []
    if rt == "codex":
        if config is None:
            return []
        choices = {key: item.get("enabled") for key, item in config["doc"].get("plugins", {}).items()
                   if isinstance(item, dict) and not host_mcp(item)}
    else:
        installed = plugin_registry(root / "installed_plugins.json").get("plugins", {})
        if not installed:
            return []
        defaults = plugin_registry(root / "configured-plugins.json")
        if "builtInMarketPlugins" not in defaults:
            raise ValueError("缺少 WorkBuddy 预置插件来源索引")
        reserved = workbuddy_reserved(defaults)
        settings = plugin_registry(spec["root"] / "settings.json").get("enabledPlugins", {})
        choices = {key: settings.get(key) for key in installed if key not in reserved}
        account_flags = workbuddy_account_flags(spec["root"])

    rows = []
    for key, enabled in choices.items():
        if not re.fullmatch(r"[\w-][\w.-]*@[\w-][\w.-]*", key):
            continue
        name, market = key.split("@")
        if market.casefold() in {"openai-primary-runtime", "openai-bundled", "openai-curated-remote", "workbuddy-builtin"}:
            continue
        package = cache / market / name
        if rt == "codex":
            manifests = package.glob("*/.codex-plugin/plugin.json")
        else:
            manifests = (Path(item["installPath"]) / ".codebuddy-plugin" / "plugin.json"
                         for item in installed[key] if isinstance(item,dict) and item.get("scope")=="user" and not host_mcp(item)
                         and isinstance(item.get("installPath"),str) and Path(item["installPath"]).is_absolute())
        if not any(path.resolve().is_relative_to(cache.resolve() / market / name) and safe_file(path)
                   and not host_mcp(plugin_registry(path)) for path in manifests):
            continue
        flags = account_flags.get(key, set()) if rt == "workbuddy" else set()
        conflict = bool(flags and flags != {enabled})
        row = plugin_row(key, name, None if conflict else enabled)
        if conflict:
            row["accountOverride"] = True
        rows.append(row)
    return rows

HOST_PATH = re.compile(r"(?:^|/)(?:(?:[\w-]*skills/)?\.system|(?:plugins/cache|cache|plugins)/(?:openai-bundled|openai-primary-runtime)|(?:resources/)?plugins/workbuddy-builtin|resources/cua_node/bin|\.cursor/skills-cursor)(?:/|$)",re.I)

def host_mcp(conf):
    if not isinstance(conf,dict):
        return False
    origins=("builtin","built-in","bundled","openclaw-bundled","preinstalled")
    if (any(conf.get(k) is True for k in ("isBuiltin","isBuiltIn","bundled","isBundled"))
            or any(conf.get(k) in origins for k in ("source","origin"))):
        return True
    cmd=conf.get("command")
    argv=cmd if isinstance(cmd,list) else [cmd]
    args=conf.get("args",[])
    return any(isinstance(arg,str) and HOST_PATH.search(arg.replace("\\","/"))
               for arg in [*argv,*(args if isinstance(args,list) else [])])

def plugin_manifests(spec):
    """Read package manifests only, leaving bundled definitions inside their owning plugin."""
    root = spec["dirs"].get("plugins")
    rows, excluded = [], []
    if not root or not root.is_dir() or root.is_symlink():
        return rows, excluded
    for package in sorted(root.iterdir()):
        if (not package.is_dir() or package.name.startswith(".") or package.is_symlink()
                or package.resolve().parent != root.resolve() or HOST_PATH.search(package.as_posix())):
            continue
        for folder in (".antigravity-plugin", ".claude-plugin", ".codex-plugin", ""):
            manifest = package / folder / "plugin.json"
            disabled = manifest.with_name(manifest.name + MARK)
            active = safe_file(manifest)
            path = manifest if active else disabled
            if not safe_file(path) or not path.resolve().is_relative_to(package.resolve()):
                continue
            key = "plugins/" + manifest.relative_to(root).as_posix()
            if host_mcp(plugin_registry(path)):
                excluded.append(key)
            else:
                rows.append({"key": key, "path": key, "type": "Plugin", "name": package.name,
                             "enabled": active, "enabledKnown": not active,
                             "rev": digest(canonical([key, active]).encode())})
            break
    return rows, excluded

def antigravity_markets(spec, rows):
    """A directory name alone does not establish the marketplace of a plugin."""
    registry = plugin_registry(spec["root"] / "config.json").get("plugins", {})
    if not isinstance(registry, dict):
        raise ValueError("Antigravity 插件索引格式无效")
    for row in rows:
        name = row["name"]
        record = registry.get(name)
        # A manifest proves installation. Read activation separately from the host.
        if isinstance(record, dict) and row.get("enabledKnown") is False:
            enabled = False if record.get("disabledForReview") is True else record.get("enabled")
            if isinstance(enabled, bool):
                row.update(enabled=enabled, enabledKnown=True,
                           rev=digest(canonical([row["key"], enabled]).encode()))
        source = record.get("installedFrom") if isinstance(record, dict) else None
        if not isinstance(source, dict):
            continue
        market = source.get("marketplace")
        if (market in ("antigravity-plugins-official", "antigravity-plugins-partners")
                and source.get("id") == f"{market}/plugin/{name}"):
            row["sourceMarket"] = market


def portable(config, fmt):
    # Only the lossless shared stdio subset; runtime-specific options stay local.
    if fmt=="dsh":
        if config.get("transport")!="stdio":
            return None
        config = {k:v for k,v in config.items() if k!="transport"}
    permitted={"type","command"} if fmt.startswith("open") else {"type","command","args"}
    if set(config)-permitted or config.get("type","local" if fmt.startswith("open") else "stdio") not in ({"local"} if fmt.startswith("open") else {"stdio"}):
        return None
    cmd=config.get("command")
    if fmt.startswith("open"):
        args=cmd if isinstance(cmd,list) else []
    else:
        extra=config.get("args",[])
        args=[cmd,*extra] if isinstance(extra,list) else []
    return args if args and all(isinstance(x,str) for x in args) and args[0] else None

def encode_portable(args,fmt):
    if fmt.startswith("open"):
        return {"type":"local","command":args}
    if fmt=="dsh":
        return {"transport":"stdio","command":args[0],"args":args[1:]}
    return {"command":args[0],"args":args[1:]}

def distribution_sources(snapshot):
    """Include unportable services so an incompatible namesake invalidates a preview."""
    groups = {}
    for rt, rec in snapshot.items():
        for row in rec["rows"]:
            if row["type"] == "MCP" and row["enabled"]:
                groups.setdefault(row["key"], {})[rt] = portable(row["config"], rec["format"])
    return groups

def legacy_github_container(key,argv):
    return bool(key=="github" and argv and re.split(r"[\\/]",argv[0])[-1].lower() in ("docker","docker.exe")
                and argv[1:]==["run","--rm","-i","ghcr.io/github/github-mcp-server"])

def present(row, fmt):
    conf=copy.deepcopy(row["config"])
    field=state_field(fmt)
    if field:
        conf[field]=not row["enabled"] if field=="disabled" else row["enabled"]
        return conf
    return conf if row["enabled"] else None

class Manager:
    def __init__(self,specs):
        self.specs=specs
        self.pending={}
        self.lock=threading.Lock()

    def detect(self):
        start_ids, warnings = set(), []
        if sys.platform == "win32":
            try:
                start_ids = windows_start_apps()
            except (OSError, subprocess.SubprocessError):
                warnings.append("未能读取 Windows 开始菜单，已检查常见安装和配置目录。")
        reports = []
        for rt,spec in self.specs.items():
            spec = active_spec(spec)
            profile, profile_limited = profile_marker(spec)
            application, app_limited = first_marker(spec.get("app_paths",()), files_only=True)
            app_id = WINDOWS_APP_IDS.get(rt)
            if not application and app_id and app_id.lower() in start_ids:
                application = "Windows 开始菜单 · "+app_id
            limited = profile_limited or app_limited or bool(app_id and warnings)
            status = "installed" if application else "profile" if profile else "unknown" if limited else "absent"
            reports.append({"id":rt, "name":spec.get("name",NAMES.get(rt,rt)), "platform":"desktop",
                            "pluginInventory":bool(profile) and has_plugin_inventory(rt,spec),
                            "kind":"standalone-agent","status":status, "application":application,"profile":profile})
        return {"runtimes":reports,"warnings":warnings}

    def inspect(self):
        result={}
        for rt,s in self.specs.items():
            s = active_spec(s)
            record={"id":rt,"platform":"desktop","kind":"standalone-agent","name":s.get("name",NAMES.get(rt,rt)),"rows":[],"status":"ready","issues":[]}
            result[rt]=record
            marker, limited = profile_marker(s)
            record["pluginInventory"] = bool(marker) and has_plugin_inventory(rt,s)
            if not marker:
                if limited:record["issues"].append("无法访问桌面配置目录")
                record["status"]="absent";continue
            if s["config"] is not None:
                record["file"]=str(s["config"])
                try:
                    cfg=load_config(s)
                    record["excludedMcp"]=[k for k,v in cfg["servers"].items() if host_mcp(v)]
                    record["excludedMcp"].extend(cfg.get("reserved",()))
                    record["excludedMcp"].extend(s.get("builtin_mcp",set())-cfg["servers"].keys())
                    rows=[mcp_row(k,v,cfg["fmt"]) for k,v in cfg["servers"].items() if isinstance(v,dict) and k not in record["excludedMcp"]]
                    record["format"] = cfg["fmt"]
                    if "readOnly" in cfg:
                        record.update(readOnly=cfg["readOnly"],file=cfg["source"])
                    else:
                        record["cfg"] = {**cfg, "path":s["config"]}
                    record["rows"].extend(rows)
                except (ValueError,OSError,TypeError) as err:
                    record["issues"].append("MCP 配置："+str(err))
            if rt == "codex":
                # Remote packages are registered separately from config.toml.
                record["remotePluginInventory"] = True
                try:
                    remote_rows, remote_excluded = codex_remote_plugins(s)
                    record["rows"].extend(remote_rows)
                    record["excluded"] = remote_excluded
                except (OSError, ValueError, TypeError):
                    record["issues"].append("无法完整读取 Codex 远程插件索引")
            if rt in PLUGIN_REGISTRIES:
                try:
                    record["rows"].extend(registered_plugins(rt,s,record.get("cfg")))
                except (OSError,ValueError,KeyError,TypeError,AttributeError) as err:
                    record["issues"].append("插件索引："+str(err))
            try:
                rows, excluded = plugin_manifests(s)
                record["rows"].extend(rows)
                record.setdefault("excluded", []).extend(excluded)
                if rt == "antigravity" and rows:
                    antigravity_markets(s,rows)
            except (ValueError,OSError) as err:
                record["issues"].append("扩展目录："+str(err))
        return result

    @staticmethod
    def public(snapshot):
        return [{k:v for k,v in r.items() if k not in {"cfg","index"}} for r in snapshot.values()]

    def plan(self, edits, share, blocked=()):
        snap=self.inspect()
        ops=[];issues=[];dirty=set();blocked=set(map(tuple,blocked))
        for rt,r in snap.items():
            r["index"]={(row["type"],row["key"]):row for row in r["rows"]}
        def add(rt,kind,key,desired,old,verb):
            if kind=="MCP" and not snap[rt].get("cfg"):
                raise ValueError("配置无法读取")
            ops.append({"rt":rt,"type":kind,"key":key,"desired":desired,"old":old,"verb":verb})
        for e in edits:
            rt,kind,key=e["rt"],e["type"],e["key"]
            if kind != "MCP":
                continue
            if host_mcp(e.get("config")) or key in snap.get(rt,{}).get("excludedMcp",[]):
                continue
            keyname=(rt,kind,key)
            if keyname in dirty:
                raise ValueError("存在重复的同步目标")
            dirty.add(keyname)
            if rt not in snap or snap[rt]["status"]=="absent":
                issues.append({"rt":rt,"key":key,"text":"运行环境未发现"});continue
            r=snap[rt];old=r["index"].get((kind,key))
            if not isinstance(e.get("enabled"),bool) or not isinstance(key,str) or not key or not isinstance(e.get("config"),dict):
                raise ValueError("无效的扩展配置")
            same = old and old["enabled"]==e["enabled"] and canonical(old["config"])==canonical(e["config"])
            if r.get("format")=="dsh" and not DSH_NAME.fullmatch(key):
                issues.append({"rt":rt,"key":key,"text":"服务名不符合 DeepSeek Harness 要求"});continue
            if e.get("portableInput") and r.get("format") in {"open1","open2","toml","dsh"}:
                args=portable(e["config"],"json")
                if not args:
                    issues.append({"rt":rt,"key":key,"text":"手工条目含无法转换的字段"});continue
                e={**e,"config":encode_portable(args,r["format"])}
                same=old and old["enabled"]==e["enabled"] and old["config"]==e["config"]
            if same:continue
            if key=="github" and e["enabled"] and legacy_github_container(key,portable(e["config"],r.get("format") or "json")):
                issues.append({"rt":rt,"key":key,"text":"请在 GitHub 统一授权面板将旧的容器配置改为直连"});continue
            if (old["rev"] if old else MISSING)!=e.get("rev"):
                issues.append({"rt":rt,"key":key,"text":"本机与工作区同时发生变化"});continue
            if "cfg" not in r:
                issues.append({"rt":rt,"key":key,"text":r.get("readOnly","此配置仅支持读取")});continue
            if not old and not e["enabled"]:continue
            add(rt,kind,key,e,old,"更新" if old and old["enabled"]==e["enabled"] else "启用" if e["enabled"] else "停用")
        if share:
            for key,sources in distribution_sources(snap).items():
                if any(k==key and t=="MCP" for _,t,k in dirty):continue
                shapes=list(sources.values())
                if any(shape and ("--github-stdio" in shape or legacy_github_container(key,shape)) for shape in shapes):
                    continue  # Shared authorization is configured only for the user's selected hosts.
                if any(x is None for x in shapes) or any(x!=shapes[0] for x in shapes):
                    issues.append({"rt":"*","key":key,"text":"含专属字段或同名定义不同，跳过跨环境分发"});continue
                for rt,r in snap.items():
                    if ((rt,key) in blocked or "cfg" not in r or key in r["cfg"]["servers"]
                            or key in r.get("excludedMcp",[]) or (rt,"MCP",key) in dirty):continue
                    if r["format"]=="dsh" and not DSH_NAME.fullmatch(key):
                        issues.append({"rt":rt,"key":key,"text":"服务名不符合 DeepSeek Harness 要求"});continue
                    conf=encode_portable(shapes[0],r["format"])
                    add(rt,"MCP",key,{"enabled":True,"config":conf},None,"分发")
        token=secrets.token_urlsafe(20)
        now=time.monotonic()
        self.pending={k:v for k,v in list(self.pending.items())[-3:] if now-v[0]<=600}
        self.pending[token]=(now,snap,ops)
        public=self.public(snap)
        for r in public:r.pop("index",None)
        return {"token":token,"runtimes":public,"actions":[{k:o[k] for k in ("rt","type","key","verb")} for o in ops],"issues":issues}

    def write_mcp(self,rt,before,ops):
        spec=active_spec(self.specs[rt])
        path=spec["config"]
        if path!=before["path"]:raise ValueError("桌面应用配置位置已变化，请重新同步")
        if path.is_symlink():raise ValueError("目标是符号链接，请直接连接实际文件")
        current=load_config(spec)
        if "readOnly" in current:raise ValueError(current["readOnly"])
        if current["sig"]!=before["sig"]:raise ValueError("预览后原配置已变更，请重新同步")
        raw=current["raw"] or ("" if before["fmt"]=="toml" else "{}")
        expected=copy.deepcopy(current["doc"])
        target=expected
        for part in before["prefix"]:target=target.setdefault(part,{})
        for op in ops:
            k=op["key"];value=present(op["desired"],before["fmt"])
            if value is None:target.pop(k,None)
            else:target[k]=value
            if before["fmt"]=="toml":
                raw=patch_toml(raw,k,value)
            elif before["fmt"]!="dsh":
                raw=patch_json(raw,before["prefix"]+[k],value)
        if before["fmt"]=="dsh":
            raw=desktop_patch(current["raw"],target)
            _,parsed,_=desktop_patch_parts(raw)
        else:
            parsed=tomllib.loads(raw) if before["fmt"]=="toml" else parse_json(raw)
        if parsed!=expected:raise ValueError("配置校验未通过，原文件已保留")
        path.parent.mkdir(parents=True,exist_ok=True)
        fd,temp=tempfile.mkstemp(prefix=".modu-",dir=path.parent)
        try:
            with os.fdopen(fd,"wb") as f:
                f.write((b"\xef\xbb\xbf" if before["bom"] else b"")+raw.encode())
                f.flush();os.fsync(f.fileno())
            if path.exists():os.chmod(temp,stat.S_IMODE(path.stat().st_mode))
            latest=load_config(spec)
            if active_spec(self.specs[rt])["config"]!=path or "readOnly" in latest or latest["sig"]!=before["sig"]:
                raise ValueError("写回前原配置发生变化")
            os.replace(temp,path)
        finally:
            Path(temp).unlink(missing_ok=True)

    def apply(self,token):
        plan=self.pending.pop(token,None)
        if not plan or time.monotonic()-plan[0]>600:raise ValueError("预览已过期，请重新同步")
        _,snap,ops=plan
        live=self.inspect() if ops else snap
        preview_sources=distribution_sources(snap)
        live_sources=distribution_sources(live)
        done=[];errors=[]
        def report(batch,fn):
            try:
                fn()
                done.extend({k:o[k] for k in ("rt","type","key")} for o in batch)
            except (ValueError,OSError,TypeError) as err:
                errors.append({"rt":batch[0]["rt"],"key":", ".join(o["key"] for o in batch),"text":str(err)})
        for rt,r in snap.items():
            mcp=[]
            for op in ops:
                if op["rt"]!=rt or op["type"]!="MCP":continue
                key=op["key"]
                if live[rt]["status"]!="ready":
                    errors.append({"rt":rt,"key":key,"text":"目标桌面配置已不可用，请重新检测"})
                    continue
                if key in live[rt].get("excludedMcp",[]):
                    errors.append({"rt":rt,"key":key,"text":"目标已有同名宿主保留服务，已跳过"})
                    continue
                if op["verb"]=="分发" and preview_sources.get(key)!=live_sources.get(key):
                    errors.append({"rt":rt,"key":key,"text":"分发来源已变化或出现不兼容的同名服务，请重新同步"})
                    continue
                mcp.append(op)
            if mcp:report(mcp,lambda:self.write_mcp(rt,r["cfg"],mcp))
        return {"done":done,"issues":errors,"runtimes":self.public(self.inspect())}


def configured_specs(home, custom_file):
    specs=locations(home)
    custom_ids=set()
    if custom_file.exists():
        raw=json.loads(custom_file.read_text(encoding="utf-8-sig"))
        for item in raw["runtimes"]:
            rt=item["id"]
            name=str(item.get("name",rt))
            if (item.get("platform")!="desktop" or item.get("kind")!="standalone-agent" or rt in RETIRED
                    or re.sub(r"[^a-z0-9]","",name.lower()) in IDE_NAMES):
                continue
            if rt in specs:
                raise ValueError("自定义桌面应用需要独立的 ID")
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",rt) or rt in custom_ids:
                raise ValueError("自定义运行环境 ID 重复或无效")
            custom_ids.add(rt)
            def resolve(value):
                return Path(os.path.expandvars(value)).expanduser().resolve()
            fmt=item.get("format","json")
            if fmt not in {"json","toml","open"}:raise ValueError("format 必须为 json、toml 或 open")
            root=resolve(item["root"])
            specs[rt]={"root":root,"config":resolve(item["config"]),"format":fmt,"name":item.get("name",rt),
                       "dirs":{"plugins":root/"plugins"}}
    return specs

# These two official plugins use the same GitHub.com MCP endpoint in PAT mode.
# Only fixed desktop applications may receive the credential, never custom runtimes.
GITHUB_ENV = {"codex":"GITHUB_PAT_TOKEN", "workbuddy":"GITHUB_PERSONAL_ACCESS_TOKEN"}
GITHUB_MARKETS = {"codex":"openai-curated", "workbuddy":"codebuddy-plugins-official"}

def github_desktop_binary(rt):
    if rt not in GITHUB_ENV:
        return None
    name = {"codex":"Codex", "workbuddy":"WorkBuddy"}[rt]
    home = Path.home()
    if sys.platform == "win32":
        roots = [home/"AppData"/"Local"/"Programs"]
        roots += [Path(os.environ[k]) for k in ("ProgramFiles","ProgramFiles(x86)") if os.environ.get(k)]
        candidates = [root/name/(name+".exe") for root in roots]
        if rt == "codex":
            aliases = home/"AppData"/"Local"/"Microsoft"/"WindowsApps"/"OpenAI.Codex_2p2nqsd0c76g0"
            candidates.extend(aliases/alias for alias in ("chatgpt-desktop.exe","Codex.exe"))
        return next((candidate for candidate in candidates if candidate.is_file()), None)
    if sys.platform == "darwin":
        for root in (home/"Applications", Path("/Applications")):
            contents = root/(name+".app")/"Contents"
            try:
                binary = plistlib.loads((contents/"Info.plist").read_bytes())["CFBundleExecutable"]
                if isinstance(binary,str) and Path(binary).name == binary:
                    candidate = contents/"MacOS"/binary
                    if candidate.is_file() and os.access(candidate,os.X_OK):
                        return candidate
            except (OSError,KeyError,ValueError,plistlib.InvalidFileException):
                continue
    return None

def workbuddy_reserved(registry):
    return {f'{row["name"]}@{row["marketplaceName"]}'
            for field in ("builtInMarketPlugins","builtInMarketPluginsMerge")
            for row in registry.get(field,[])}


def github_local_server():
    binary = shutil.which("github-mcp-server")
    if binary:
        return {"command":str(Path(binary).resolve()),"args":["stdio"],"kind":"binary"}
    return None

def shared_program(program):
    """Use installed desktop tools rather than searching a host's project or working directory."""
    if sys.platform == "win32":
        system = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        local = Path.home()/"AppData/Local"
        roots = {
            "vault": [root/gitdir/arch/"libexec/git-core/git-credential-wincred.exe"
                      for root,gitdir in ((system,"Git"),(local,"Programs/Git")) for arch in ("ucrt64","mingw64")],
            "gh": [system/"GitHub CLI/gh.exe",local/"Programs/GitHub CLI/gh.exe"],
        }
    elif sys.platform == "darwin":
        roots = {k:[Path(prefix)/"bin"/k for prefix in ("/opt/homebrew","/usr/local")] for k in ("gh",)}
        roots["vault"] = [Path(prefix)/"libexec/git-core/git-credential-osxkeychain" for prefix in (
            "/Library/Developer/CommandLineTools/usr","/Applications/Xcode.app/Contents/Developer/usr",
            "/opt/homebrew/opt/git","/usr/local/opt/git","/usr")]
    else:
        return None
    return next((str(path.resolve()) for path in roots[program] if path.is_file() and os.access(path,os.X_OK)),None)


def shared_env():
    # A desktop host's custom Git settings must not select the credential source.
    keep = ("SYSTEMROOT","WINDIR","SYSTEMDRIVE","USERPROFILE","HOME","LOCALAPPDATA","APPDATA","PROGRAMDATA",
            "TEMP","TMP","TMPDIR","LANG","LC_ALL","USER","LOGNAME")
    return {k:os.environ[k] for k in keep if k in os.environ}


def vault_github(operation, record=None):
    helper = shared_program("vault")
    if not helper:
        raise ValueError("请安装 Git 的系统凭证组件后重新检测。")
    fields = "protocol=https\nhost=modu-github.invalid\nusername=modu\n"
    if operation=="store":
        fields += "password="+json.dumps(record,separators=(",",":"),ensure_ascii=True)+"\n"
    try:
        result = subprocess.run([helper,operation], input=(fields+"\n").encode(), capture_output=True,
                                cwd=Path(helper).parent, env=shared_env(),timeout=15)
    except (OSError,subprocess.TimeoutExpired):
        raise ValueError("系统凭证库无法访问。") from None
    if result.returncode:
        raise ValueError("系统凭证库操作失败，请检查凭证库是否已解锁。")
    if operation=="get":
        for line in result.stdout.splitlines():
            if line.startswith(b"password="):
                try:
                    entry=json.loads(line[9:])
                    if (isinstance(entry,dict) and entry.get("mode") in ("gh","pat")
                            and re.fullmatch(r"[A-Za-z0-9-]{1,39}",entry.get("login",""))):
                        return entry
                except (ValueError,TypeError):
                    pass
                raise ValueError("统一授权记录无法读取，请重新连接 GitHub。")
    return None


def shared_gh_token(login=None):
    gh=shared_program("gh")
    if not gh:raise ValueError("未找到 GitHub CLI，请使用个人访问令牌连接。")
    cmd=[gh,"auth","token","--hostname","github.com"]
    if login:cmd.extend(["--user",login])
    try:
        result=subprocess.run(cmd,capture_output=True,stdin=subprocess.DEVNULL,timeout=12,cwd=Path(gh).parent,env=shared_env())
    except (OSError,subprocess.TimeoutExpired):
        raise ValueError("无法读取本机 GitHub 登录。") from None
    token=result.stdout.strip()
    if result.returncode or not re.fullmatch(rb"[A-Za-z0-9_.-]{20,512}",token):
        raise ValueError("没有可复用的 GitHub 登录，请登录 GitHub CLI 或使用个人访问令牌。")
    return token.decode("ascii")


def github_account(token):
    # A fixed HTTPS origin with no redirect handling keeps credentials on api.github.com.
    import http.client
    conn=http.client.HTTPSConnection("api.github.com",timeout=12)
    try:
        conn.request("GET","/user",headers={"Authorization":"Bearer "+token,"User-Agent":"Modu-Desktop","Accept":"application/vnd.github+json"})
        response=conn.getresponse()
        if response.status in (401,403):
            raise ValueError("GitHub 拒绝了本次授权，请检查凭证和账号访问权限。")
        if response.status!=200:
            raise ValueError("GitHub 暂时无法验证账号，请稍后重试。")
        login=json.loads(response.read(65536)).get("login")
        if not isinstance(login,str) or not re.fullmatch(r"[A-Za-z0-9-]{1,39}",login):
            raise ValueError("无法确认 GitHub 账号。")
        return login
    except (OSError,http.client.HTTPException):
        raise ValueError("无法连接 GitHub 验证账号，请检查网络。") from None
    finally:
        conn.close()


def shared_github_status():
    supported=bool(shared_program("vault"))
    entry=None
    issue=""
    if supported:
        try:entry=vault_github("get")
        except ValueError as err:issue=str(err)
    return {"supported":supported,"gh":bool(shared_program("gh")),"login":entry["login"] if entry else "",
            "mode":entry["mode"] if entry else "", "issue":issue, "server":"https://api.githubcopilot.com/mcp/",
            "config":{"command":sys.executable,"args":["-I",str(Path(__file__).resolve()),"--github-stdio"]}}


def authorize_github(args):
    mode=args.get("mode")
    if mode=="disconnect":
        vault_github("erase")
        if vault_github("get") is not None:raise ValueError("系统凭证库尚未移除 Modu 授权。")
    else:
        if mode=="gh":
            token=shared_gh_token()
        elif mode=="pat":
            token=args.get("pat")
            if not isinstance(token,str) or not re.fullmatch(r"(?:github_pat_|ghp_)[A-Za-z0-9_]{20,240}",token):
                raise ValueError("请输入有效的 GitHub 个人访问令牌。")
        else:
            raise ValueError("未知的 GitHub 授权方式。")
        login=github_account(token)
        verify_github_mcp(token)
        record={"mode":mode,"login":login,"revision":secrets.token_hex(16)}
        if mode=="pat":record["pat"]=token
        vault_github("store",record)
        if (vault_github("get") or {}).get("revision")!=record["revision"]:
            raise ValueError("系统凭证库未保存本次授权。")
    return shared_github_status()


def github_rpc_messages(response):
    kind=response.headers.get_content_type()
    if kind=="application/json":
        data=response.read(LIMIT+1)
        if len(data)>LIMIT:raise ValueError("GitHub MCP 响应过大。")
        yield json.loads(data)
    elif kind=="text/event-stream":
        data=[];size=0
        while True:
            line=response.readline(LIMIT+1)
            if len(line)>LIMIT:raise ValueError("GitHub MCP 事件过大。")
            value=line.rstrip(b"\r\n")
            if not value:
                if data:yield json.loads(b"\n".join(data))
                data=[];size=0
                if not line:break
            elif value.startswith(b"data:"):
                piece=value[5:].removeprefix(b" ")
                size+=len(piece)+1
                if size>LIMIT:raise ValueError("GitHub MCP 事件过大。")
                if piece or data:data.append(piece)
    else:
        raise ValueError("GitHub MCP 返回了未知的响应格式。")


class GithubRemote:
    """Bridge newline-delimited stdio to the fixed GitHub.com Streamable HTTP endpoint."""
    def __init__(self):
        self.session=""
        self.version=""

    def headers(self,token):
        headers={"Authorization":"Bearer "+token,"Accept":"application/json, text/event-stream",
                 "Content-Type":"application/json","User-Agent":"Modu-Desktop"}
        if self.session:headers["Mcp-Session-Id"]=self.session
        if self.version:headers["MCP-Protocol-Version"]=self.version
        return headers

    def post(self,token,message,emit):
        headers=self.headers(token)
        method=message.get("method")
        if isinstance(method,str) and re.fullmatch(r"[\w./-]{1,120}",method,flags=re.ASCII):
            headers["Mcp-Method"]=method
            params=message.get("params")
            name=params.get("name") if isinstance(params,dict) else None
            if isinstance(name,str) and re.fullmatch(r"[\w.-]{1,128}",name,flags=re.ASCII):headers["Mcp-Name"]=name
        conn=http.client.HTTPSConnection("api.githubcopilot.com",timeout=60)
        try:
            conn.request("POST","/mcp/",json.dumps(message,ensure_ascii=True).encode(),headers)
            response=conn.getresponse()
            if response.status in (401,403):
                raise ValueError("GitHub MCP 拒绝访问，请检查账号权限或更换 PAT。")
            if response.status==404 and self.session:raise ValueError("GitHub MCP 会话已失效，请重连宿主。")
            request=method is not None and "id" in message
            if response.status==202 and not request:return
            if response.status!=200:raise ValueError("GitHub MCP 请求失败（HTTP "+str(response.status)+"）。")
            if method=="initialize":
                self.session=response.getheader("Mcp-Session-Id","")
            for item in github_rpc_messages(response):
                if not isinstance(item,dict) or item.get("jsonrpc")!="2.0":raise ValueError("GitHub MCP 响应格式无效。")
                matched=request and item.get("id")==message["id"] and ("result" in item or "error" in item)
                if matched and method=="initialize" and isinstance(item.get("result"),dict):
                    self.version=item["result"].get("protocolVersion","")
                emit(item)
                if matched:return
            if request:raise ValueError("GitHub MCP 未返回请求结果。")
        except (OSError,http.client.HTTPException):
            raise ValueError("无法连接 GitHub 官方 MCP 服务。") from None
        finally:
            conn.close()

    def close(self,token):
        if not self.session:return
        conn=http.client.HTTPSConnection("api.githubcopilot.com",timeout=3)
        try:
            conn.request("DELETE","/mcp/",headers=self.headers(token))
            conn.getresponse().close()
        except (OSError,http.client.HTTPException):
            pass
        finally:
            conn.close()


def verify_github_mcp(token):
    remote=GithubRemote()
    def ask(number,method,params):
        reply=[]
        remote.post(token,{"jsonrpc":"2.0","id":number,"method":method,"params":params},reply.append)
        return next((item["result"] for item in reply if item.get("id")==number and isinstance(item.get("result"),dict)),{})
    try:
        if not ask(1,"initialize",{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"Modu","version":"1"}}).get("protocolVersion"):
            raise ValueError("GitHub MCP 握手未成功。")
        remote.post(token,{"jsonrpc":"2.0","method":"notifications/initialized"},lambda item:None)
        if not isinstance(ask(2,"tools/list",{}).get("tools"),list):raise ValueError("账号无法访问 GitHub MCP 工具清单。")
    finally:
        remote.close(token)


def run_shared_github():
    entry=vault_github("get")
    if not entry:raise ValueError("请先在 Modu 中连接 GitHub 账号。")
    token=shared_gh_token(entry["login"]) if entry["mode"]=="gh" else entry.get("pat")
    if not isinstance(token,str) or not token:raise ValueError("请重新连接 GitHub 账号。")
    remote=GithubRemote()
    output_lock=threading.Lock()
    slots=threading.BoundedSemaphore(16)
    def emit(obj):
        data=json.dumps(obj,ensure_ascii=False,separators=(",",":")).encode()+b"\n"
        with output_lock:
            sys.stdout.buffer.write(data);sys.stdout.buffer.flush()
    def dispatch(message):
        try:
            current=vault_github("get")
            if not current or current["revision"]!=entry["revision"]:
                raise ValueError("Modu 的 GitHub 授权已更改，请重启服务。")
            remote.post(token,message,emit)
        except (ValueError,KeyError) as err:
            if "id" in message and "method" in message:
                emit({"jsonrpc":"2.0","id":message["id"],"error":{"code":-32000,"message":str(err)}})
    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            while line:=sys.stdin.buffer.readline(LIMIT+1):
                if len(line)>LIMIT:raise ValueError("MCP 请求过大。")
                try:message=json.loads(line)
                except ValueError:message=None
                if not isinstance(message,dict) or message.get("jsonrpc")!="2.0":
                    emit({"jsonrpc":"2.0","id":None,"error":{"code":-32600,"message":"无效的 MCP 请求"}})
                    continue
                if "method" not in message or message.get("method") in ("initialize","notifications/initialized","notifications/cancelled"):
                    dispatch(message)
                else:
                    slots.acquire()
                    pool.submit(dispatch,message).add_done_callback(lambda done:slots.release())
    finally:
        remote.close(token)
    return 0


def github_targets(manager, detected):
    targets = []
    for row in detected:
        rt = row["id"]
        if rt not in GITHUB_ENV or row["status"] not in ("installed","profile"):
            continue
        try:
            binary = github_desktop_binary(rt)
        except OSError:
            binary = None
        if not binary and row["status"] != "installed":
            continue
        if rt == "workbuddy":
            try:
                defaults = plugin_registry(manager.specs[rt]["root"]/"plugins"/"configured-plugins.json")
                if "github@"+GITHUB_MARKETS[rt] in workbuddy_reserved(defaults):
                    continue
            except (OSError,ValueError,KeyError,TypeError):
                continue
        targets.append({"id":rt,"canLaunch":binary is not None})
    return targets

def launch_github_hosts(manager, args):
    chosen = args.get("hosts")
    if (not isinstance(chosen,list) or not 1 <= len(chosen) <= len(GITHUB_ENV)
            or not all(isinstance(rt,str) and rt in GITHUB_ENV for rt in chosen) or len(set(chosen)) != len(chosen)):
        raise ValueError("请选择支持 GitHub 插件的桌面应用。")
    if args.get("useShared") is True:
        entry=vault_github("get")
        if not entry or entry["mode"]!="pat":
            raise ValueError("请先在 Modu 中连接共享 PAT。")
        token=entry.get("pat")
    else:
        token = args.get("pat") or os.environ.get("MODU_GITHUB_PAT")
    if not isinstance(token,str) or not re.fullmatch(r"(?:github_pat_|ghp_)[A-Za-z0-9_]{20,240}",token):
        raise ValueError("请输入 GitHub 个人访问令牌，或在启动 Modu 前设置 MODU_GITHUB_PAT。")
    available = {t["id"] for t in github_targets(manager,manager.detect()["runtimes"]) if t["canLaunch"]}
    results = []
    for rt in chosen:
        try:
            app = github_desktop_binary(rt) if rt in available else None
        except OSError:
            app = None
        started = False
        if app:
            env = os.environ.copy()
            for key in (*GITHUB_ENV.values(),"MODU_GITHUB_PAT","GH_TOKEN","GITHUB_TOKEN"):
                env.pop(key,None)
            env[GITHUB_ENV[rt]] = token
            try:
                subprocess.Popen([str(app)], env=env, cwd=str(app.parent), stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                started = True
            except OSError:
                pass
        results.append({"id":rt,"started":started})
    return results

class LocalServer(ThreadingHTTPServer):
    allow_reuse_port = False

    def server_bind(self):
        if sys.platform == "win32":
            # With SO_REUSEADDR two Windows launchers can accept each other's sessions.
            self.allow_reuse_address = False
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def start_server(folder, specs, port=47635):
    manager=Manager(specs)
    secret=secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send_content(self,status,body,kind):
            self.send_response(status)
            self.send_header("Content-Type",kind)
            self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("X-Frame-Options","DENY")
            self.end_headers();self.wfile.write(body)
        def api(self,status,obj):
            self.send_content(status,json.dumps(obj,ensure_ascii=False).encode(),"application/json; charset=utf-8")
        def host_ok(self):
            return self.headers.get("Host")==f"127.0.0.1:{self.server.server_port}"
        def do_GET(self):
            if self.path!="/" or not self.host_ok():return self.api(404,{"error":"页面不存在"})
            self.send_content(200,(folder/"Modu.html").read_bytes(),"text/html; charset=utf-8")
        def do_POST(self):
            if (not self.host_ok() or self.headers.get("Origin")!="http://"+self.headers.get("Host","")
                    or not secrets.compare_digest(self.headers.get("X-Modu-Session",""),secret)):
                return self.api(403,{"error":"请从本机启动器打开 Modu"})
            try:
                n=int(self.headers.get("Content-Length",0))
                if n<0 or n>LIMIT:raise ValueError("请求过大")
                if self.headers.get_content_type()!="application/json":raise ValueError("请求格式无效")
                args=json.loads(self.rfile.read(n))
                if args.get("scope")!="desktop":raise ValueError("请重新打开新版 Modu 桌面同步页面")
                if self.path=="/api/detect":
                    detection=manager.detect()
                    if args.get("inventory") is True:
                        with manager.lock:
                            detection["inventory"]=manager.public(manager.inspect())
                    detection["githubPlugin"] = {
                        "targets": github_targets(manager,detection["runtimes"]),
                        "hasCredential": bool(os.environ.get("MODU_GITHUB_PAT")),
                        "localServer": github_local_server(),
                        "sharedAuth": shared_github_status()}
                    return self.api(200,{"scope":"desktop",**detection})
                if self.path=="/api/github-auth":
                    with manager.lock:
                        shared=authorize_github(args)
                    return self.api(200,{"scope":"desktop","sharedAuth":shared})
                if self.path=="/api/github-launch":
                    results=launch_github_hosts(manager,args)
                    return self.api(200,{"scope":"desktop","results":results})
                with manager.lock:
                    if self.path=="/api/plan":
                        value=manager.plan(args.get("edits",[]),args.get("share") is True,args.get("blocked",[]))
                    elif self.path=="/api/apply":
                        value=manager.apply(args["token"])
                    else:return self.api(404,{"error":"请求不存在"})
                self.api(200,{"scope":"desktop",**value})
            except (OSError,ValueError,KeyError,TypeError,IndexError) as err:
                self.api(400,{"error":str(err)})
    server=LocalServer(("127.0.0.1",port),Handler)
    return server,f"http://127.0.0.1:{server.server_port}/#modu={secret}"

def start_launcher(folder, specs, port=None):
    if port is not None:
        return start_server(folder, specs, port)
    try:
        return start_server(folder, specs)
    except OSError as err:
        if err.errno != errno.EADDRINUSE and getattr(err, "winerror", None) != 10048:
            raise
    # An existing launcher can serve new HTML while still running the old detection code.
    print("Default port in use. Opening Modu on another local port.")
    return start_server(folder, specs, 0)


def main():
    if sys.argv[1:]==["--github-stdio"]:
        try:
            raise SystemExit(run_shared_github())
        except (ValueError,OSError) as err:
            print(str(err),file=sys.stderr)
            raise SystemExit(1)
    parser=argparse.ArgumentParser(description="Modu 本机同步")
    parser.add_argument("--port",type=int)
    parser.add_argument("--no-browser",action="store_true")
    args=parser.parse_args()
    folder = Path(__file__).resolve().parent
    frontend = folder
    if not (folder / "Modu.html").is_file():
        if not (folder / "web" / "index.html").is_file() or not (folder / "scripts" / "build.py").is_file():
            raise SystemExit("Place modu_sync.py next to Modu.html or run it from the source checkout.")
        from scripts.build import build
        frontend = folder / "dist"
        build(frontend)

    specs = configured_specs(Path.home(), folder / "modu-runtimes.json")
    server, url = start_launcher(frontend, specs, args.port)
    if args.no_browser:print(url)
    else:webbrowser.open(url)
    print("Modu is running. Keep this window open. Press Ctrl+C to stop.")
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()

if __name__=="__main__":main()
