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
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import secrets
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
READ_ONLY = {"Plugin", "Hook"}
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

    shared = home/".agents"/"skills"
    codex = Path(env.get("CODEX_HOME") or home/".codex")
    add("codex", codex, codex/"config.toml", "toml",
        {"skills":shared, "codex-skills":codex/"skills", "agents":codex/"agents"},
        [codex/".codex-global-state.json", appdata/"Codex"])
    specs["codex"]["host_skill_roots"] = [codex/"skills"/".system", home/".cursor"/"skills-cursor"]
    oc = Path(env.get("XDG_CONFIG_HOME") or home/".config")/"opencode"
    oc_config = Path(env["OPENCODE_CONFIG"]) if env.get("OPENCODE_CONFIG") else oc/("opencode.jsonc" if (oc/"opencode.jsonc").exists() else "opencode.json")
    add("opencode", oc, oc_config, "open", {**{k:oc/k for k in ("skills","agents","commands","rules","hooks","plugins")}, "shared-skills":shared},
        [appdata/"ai.opencode.desktop", data/"ai.opencode.desktop"])
    work = home/".workbuddy"
    add("workbuddy", work, work/"mcp.json", "json", {"skills":work/"skills"}, [work, appdata/"WorkBuddy"])
    specs["workbuddy"]["skill_index"] = work/".skill-list-cache.json"
    ag = home/".gemini"/"config"
    add("antigravity", ag, ag/"mcp_config.json", "json", {k:ag/k for k in ("skills","plugins","agents","rules")},
        [home/".gemini"/"antigravity"])
    zcode = home/".zcode"
    add("zcode", zcode, None, "skills", {"skills":zcode/"skills"}, [appdata/"ZCode"])
    dsh = Path(env.get("DSH_HOME") or home/".dsh")
    desktop = dsh/"profiles"/"desktop"
    add("deepseek", dsh, desktop/"cordis.patch.yml", "dsh", {"skills":dsh/"skills",
        "shared-skills":Path(env.get("DSH_AGENTS_HOME") or home/".agents")/"skills"}, [desktop/"package.json"])
    cline = Path(env.get("CLINE_DATA_DIR") or home/".cline"/"data")
    cline_cfg = Path(env.get("CLINE_MCP_SETTINGS_PATH") or cline/"settings"/"cline_mcp_settings.json")
    add("cline-desktop", cline, cline_cfg, "disabled-json", {}, [appdata/"bot.cline.app", data/"bot.cline.app"])
    claude = appdata/"Claude"
    cfg = claude/"claude_desktop_config.json"
    add("claude-desktop", claude, cfg, "json", {}, [cfg, claude/"Preferences"])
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
    if fmt=="open":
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
    return {"raw":raw,"doc":doc,"fmt":fmt,"prefix":prefix,"servers":servers,"sig":digest(data),"bom":data.startswith(b"\xef\xbb\xbf")}

def state_field(fmt):
    return {"toml":"enabled","open1":"enabled","open2":"disabled","disabled-json":"disabled","dsh":"disabled"}.get(fmt)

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

def registered_plugins(rt, spec, config):
    """Match user registrations with installed manifests; a cached version alone is insufficient."""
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
        reserved = {f'{row["name"]}@{row["marketplaceName"]}'
                    for field in ("builtInMarketPlugins", "builtInMarketPluginsMerge")
                    for row in defaults.get(field, [])}
        settings = plugin_registry(spec["root"] / "settings.json").get("enabledPlugins", {})
        choices = {key: settings.get(key) for key in installed if key not in reserved}

    rows = []
    for key, enabled in choices.items():
        if not re.fullmatch(r"[\w-][\w.-]*@[\w-][\w.-]*", key):
            continue
        name, market = key.split("@")
        if market.casefold() in {"openai-primary-runtime", "openai-bundled", "workbuddy-builtin"}:
            continue
        package = cache / market / name
        if rt == "codex":
            manifests = package.glob("*/.codex-plugin/plugin.json")
        else:
            manifests = (Path(item["installPath"]) / ".codebuddy-plugin" / "plugin.json"
                         for item in installed[key] if isinstance(item,dict) and item.get("scope")=="user" and not host_mcp(item)
                         and isinstance(item.get("installPath"),str) and Path(item["installPath"]).is_absolute())
        if not any(path.resolve().is_relative_to(cache.resolve() / market / name) and safe_file(path)
                   for path in manifests):
            continue
        identity = "plugins/" + key
        row = {"key":identity, "path":identity, "type":"Plugin", "name":name, "enabled":enabled is True,
               "rev":digest(canonical([key,enabled]).encode())}
        if not isinstance(enabled, bool):
            row["enabledKnown"] = False
        rows.append(row)
    return rows

HOST_PATH = re.compile(r"(?:^|/)(?:(?:[\w-]*skills/)?\.system|(?:plugins/cache|cache|plugins)/(?:openai-bundled|openai-primary-runtime)|(?:resources/)?plugins/workbuddy-builtin|\.cursor/skills-cursor)(?:/|$)",re.I)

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

def host_paths(spec):
    index=spec.get("skill_index")
    if not index or not index.is_file() or index.stat().st_size>LIMIT:
        return set()
    try:
        data=json.loads(index.read_bytes())
        rows=data.get("results",[]) if isinstance(data,dict) else []
        return {Path(r["filePath"]) for r in rows if isinstance(r,dict) and host_mcp(r)
                and isinstance(r.get("filePath"),str) and Path(r["filePath"]).is_absolute()}
    except (OSError, ValueError, TypeError):
        return set()

def skill_fingerprint(path):
    if not safe_file(path) or path.stat().st_size > LIMIT:
        return None
    return digest(path.read_bytes().replace(b"\r\n", b"\n"))

def bundled_skill_signatures(specs, builtins):
    references = set(builtins)
    for spec in specs.values():
        for root in spec.get("host_skill_roots", ()):
            try:
                references.update(root.glob("*/SKILL.md"))
            except OSError:
                continue
    signatures = {}
    for path in references:
        if path.name.casefold() != "skill.md":
            continue
        try:
            stamp = skill_fingerprint(path)
        except OSError:
            continue
        if stamp:
            signatures.setdefault(path.parent.name.casefold(), set()).add(stamp)
    return signatures

def definitions(spec,builtins,own_builtins,signatures):
    items, files, excluded, reserved = [], {}, [], set()
    reserved.update(p.parent.name for p in own_builtins if p.name.lower()=="skill.md")
    for group, root in spec["dirs"].items():
        if not root.is_dir() or root.is_symlink():
            continue
        if group.endswith("skills"):
            system=root/".system"
            if system.is_dir() and not system.is_symlink():
                reserved.update(p.parent.name for p in system.glob("*/SKILL.md"))
        for parent, dirs, names in os.walk(root,followlinks=False):
            parent = Path(parent)
            if HOST_PATH.search(parent.as_posix()):
                dirs.clear()
                continue
            dirs[:] = [d for d in dirs if (not d.startswith(".") or d in {".claude-plugin",".codex-plugin",".antigravity-plugin"}) and d not in {"node_modules","dist","vendor","__pycache__"} and not (parent/d).is_symlink() and not getattr(parent/d,"is_junction",lambda:False)()]
            dsh_skills = spec["format"]=="dsh" and group.endswith("skills")
            if dsh_skills and parent!=root:
                dirs.clear()
            for name in names:
                path = parent/name
                if not safe_file(path):
                    continue
                base = name.removesuffix(MARK)
                if dsh_skills and parent==root and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*\.md",base):
                    kind,label="Skill",base[:-3]
                elif group.endswith("skills") and base.lower()=="skill.md" and (not dsh_skills or
                        parent.parent==root and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",parent.name)):
                    kind, label = "Skill",parent.name
                elif group in {"agents","commands","rules"} and base.lower().endswith(".md"):
                    kind,label={"agents":"Agent","commands":"Command","rules":"Rule"}[group],base[:-3]
                elif group=="hooks" and base=="hooks.json":
                    kind,label="Hook",parent.name
                elif group=="plugins" and base=="plugin.json":
                    kind,label="Plugin",parent.parent.name if parent.name.startswith(".") else parent.name
                else:
                    continue
                key = group+"/"+(parent/base).relative_to(root).as_posix()
                native_copy = (kind=="Skill" and base.lower()=="skill.md" and label.casefold() in signatures
                               and skill_fingerprint(path) in signatures[label.casefold()])
                if (parent/base) in builtins or native_copy:
                    excluded.append(key)
                    if kind=="Skill":reserved.add(label)
                    continue
                if key in files:
                    raise ValueError("发现同时启用和停用的文件 "+key)
                enabled = name==base
                facts=path.stat()
                rev = digest(canonical([key,enabled,facts.st_size,facts.st_mtime_ns]).encode())
                files[key] = path
                items.append({"key":key,"path":key,"type":kind,"name":label,"enabled":enabled,"rev":rev})
    return items, files, excluded, reserved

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

def present(row, fmt):
    conf=copy.deepcopy(row["config"])
    field=state_field(fmt)
    if field:
        conf[field]=not row["enabled"] if field=="disabled" else row["enabled"]
        return conf
    return conf if row["enabled"] else None

def skill_tree(root,protected=()):
    if root.is_symlink() or getattr(root,"is_junction",lambda:False)():
        raise ValueError("技能目录是链接")
    files={}
    for parent,dirs,names in os.walk(root,followlinks=False):
        parent=Path(parent)
        for name in dirs:
            p=parent/name
            if HOST_PATH.search(p.as_posix()):
                raise ValueError("技能包包含宿主预置目录，已跳过整包分发")
            if name in {".git","node_modules"} or p.is_symlink() or getattr(p,"is_junction",lambda:False)():
                raise ValueError("技能包含独立仓库、依赖目录或链接")
        for name in names:
            p=parent/name
            if p in protected:
                raise ValueError("技能包包含宿主预置扩展，已跳过整包分发")
            if not safe_file(p) or name==".env" or name.startswith(".env."):
                raise ValueError("技能包含链接或本机环境文件")
            rel=p.relative_to(root).as_posix()
            with p.open("rb") as f:files[rel]=hashlib.file_digest(f,"sha256").hexdigest()
    if "SKILL.md" not in files:raise ValueError("技能包缺少启用的 SKILL.md")
    return files

def copy_skill(source,target,expected):
    if target.exists() or target.is_symlink():raise ValueError("目标目录已存在，已跳过")
    if skill_tree(source)!=expected:raise ValueError("预览后源技能发生变化")
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".modu-stage-",dir=target.parent) as staging:
        stage=Path(staging)/"bundle"
        # Copy precisely the reviewed regular files; SKILL.md appears only at publication.
        for name in expected:
            src=source/name
            if not safe_file(src) or not src.resolve().is_relative_to(source.resolve()):raise ValueError("源路径已变化")
            out=stage/name;out.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,out)
        if skill_tree(stage)!=expected:raise ValueError("复制内容校验失败")
        if target.exists() or target.is_symlink():raise ValueError("目标目录已存在")
        stage.rename(target)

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
            profile, profile_limited = profile_marker(spec)
            application, app_limited = first_marker(spec.get("app_paths",()), files_only=True)
            app_id = WINDOWS_APP_IDS.get(rt)
            if not application and app_id and app_id.lower() in start_ids:
                application = "Windows 开始菜单 · "+app_id
            limited = profile_limited or app_limited or bool(app_id and warnings)
            status = "installed" if application else "profile" if profile else "unknown" if limited else "absent"
            reports.append({"id":rt, "name":spec.get("name",NAMES.get(rt,rt)), "platform":"desktop",
                            "kind":"standalone-agent","status":status, "application":application,"profile":profile})
        return {"runtimes":reports,"warnings":warnings}

    def inspect(self, *, known_skills=None):
        result={}
        indexed={rt:host_paths(spec) for rt,spec in self.specs.items()}
        builtins=set().union(*indexed.values())
        signatures=bundled_skill_signatures(self.specs,builtins)
        if known_skills is not None:
            known_skills.update({name:sorted(values) for name,values in signatures.items()})
        for rt,s in self.specs.items():
            record={"id":rt,"platform":"desktop","kind":"standalone-agent","name":s.get("name",NAMES.get(rt,rt)),"rows":[],"status":"ready","issues":[]}
            result[rt]=record
            marker, limited = profile_marker(s)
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
                    record.update(cfg=cfg,format=cfg["fmt"])
                    record["rows"].extend(rows)
                except (ValueError,OSError,TypeError) as err:
                    record["issues"].append("MCP 配置："+str(err))
            if rt in {"codex","workbuddy"}:
                try:
                    record["rows"].extend(registered_plugins(rt,s,record.get("cfg")))
                except (OSError,ValueError,KeyError,TypeError,AttributeError) as err:
                    record["issues"].append("插件索引："+str(err))
            try:
                rows, files, excluded, reserved=definitions(s,builtins,indexed[rt],signatures)
                record["rows"].extend(rows)
                record["files"]=files
                record["excluded"]=excluded
                record["reserved"]=reserved
            except (ValueError,OSError) as err:
                record["issues"].append("扩展目录："+str(err))
        # A shared file keeps its host ownership through every runtime that sees it.
        protected=set(builtins)
        for rt,r in result.items():
            for key in r.get("excluded",[]):
                group,rel=key.split("/",1)
                protected.add(self.specs[rt]["dirs"][group]/rel)
        if protected:
            for r in result.values():
                keep=[]
                for row in r["rows"]:
                    path=r.get("files",{}).get(row.get("path"))
                    if path and path.with_name(path.name.removesuffix(MARK)) in protected:
                        r["excluded"].append(row["key"])
                        del r["files"][row["key"]]
                        if row["type"]=="Skill":r["reserved"].add(row["name"])
                    else:keep.append(row)
                r["rows"]=keep
        for rt,r in result.items():
            r["protected_paths"]=protected
            r["excludedSkillFiles"]=[str(self.specs[rt]["dirs"][group]/rel) for group,rel in
                                     (key.split("/",1) for key in r.get("excluded",[])) if group.endswith("skills")]
        return result

    def reserved_target(self,target,snapshot):
        if HOST_PATH.search(target.resolve().as_posix()):return True
        for rt,r in snapshot.items():
            if target.name not in r.get("reserved",()):continue
            if any(target.parent==path for group,path in self.specs[rt]["dirs"].items() if group.endswith("skills")):
                return True
        return False

    @staticmethod
    def public(snapshot):
        return [{k:v for k,v in r.items() if k not in {"cfg","files","index","reserved","protected_paths"}} for r in snapshot.values()]

    def plan(self, edits, share, blocked=(), skills=False):
        snap=self.inspect()
        ops=[];issues=[];dirty=set();groups={};blocked=set(map(tuple,blocked))
        for rt,r in snap.items():
            r["index"]={(row["type"],row["key"]):row for row in r["rows"]}
        def add(rt,kind,key,desired,old,verb):
            if kind=="MCP" and not snap[rt].get("cfg"):
                raise ValueError("配置无法读取")
            ops.append({"rt":rt,"type":kind,"key":key,"desired":desired,"old":old,"verb":verb})
        for e in edits:
            rt,kind,key=e["rt"],e["type"],e["key"]
            if kind=="MCP" and (host_mcp(e.get("config")) or key in snap.get(rt,{}).get("excludedMcp",[])):
                continue
            keyname=(rt,kind,key)
            if keyname in dirty:
                raise ValueError("存在重复的同步目标")
            dirty.add(keyname)
            if rt not in snap or snap[rt]["status"]=="absent":
                issues.append({"rt":rt,"key":key,"text":"运行环境未发现"});continue
            r=snap[rt];old=r["index"].get((kind,key))
            if kind!="MCP" and isinstance(key,str) and (key in r.get("excluded",[]) or HOST_PATH.search(key)):
                continue
            if not isinstance(e.get("enabled"),bool) or not isinstance(key,str) or not key or (kind=="MCP" and not isinstance(e.get("config"),dict)):
                raise ValueError("无效的扩展配置")
            same = old and old["enabled"]==e["enabled"] and (kind!="MCP" or canonical(old["config"])==canonical(e["config"]))
            if kind=="MCP" and r.get("format")=="dsh" and not DSH_NAME.fullmatch(key):
                issues.append({"rt":rt,"key":key,"text":"服务名不符合 DeepSeek Harness 要求"});continue
            if e.get("portableInput") and kind=="MCP" and r.get("format") in {"open1","open2","toml","dsh"}:
                args=portable(e["config"],"json")
                if not args:
                    issues.append({"rt":rt,"key":key,"text":"手工条目含无法转换的字段"});continue
                e={**e,"config":encode_portable(args,r["format"])}
                same=old and old["enabled"]==e["enabled"] and old["config"]==e["config"]
            if same:continue
            if (old["rev"] if old else MISSING)!=e.get("rev") or (kind!="MCP" and not old):
                issues.append({"rt":rt,"key":key,"text":"本机与工作区同时发生变化"});continue
            if kind in READ_ONLY or (kind=="MCP" and "cfg" not in r):
                issues.append({"rt":rt,"key":key,"text":"此配置仅支持读取"});continue
            if kind!="MCP" and old and sum(1 for env in snap.values() if r["files"][key] in env.get("files",{}).values())>1:
                issues.append({"rt":rt,"key":key,"text":"定义文件被多个环境共用，已跳过单环境改名"});continue
            if kind=="MCP" and not old and not e["enabled"]:continue
            add(rt,kind,key,e,old,"更新" if old and old["enabled"]==e["enabled"] else "启用" if e["enabled"] else "停用")
        if share:
            for rt,r in snap.items():
                for row in r["rows"]:
                    if row["type"]!="MCP":continue
                    groups.setdefault(row["key"],[]).append((rt,row))
            for key,entries in groups.items():
                if any(k==key and t=="MCP" for _,t,k in dirty):continue
                enabled=[(rt,row) for rt,row in entries if row["enabled"]]
                if not enabled:continue
                shapes=[portable(row["config"],snap[rt]["format"]) for rt,row in enabled]
                if any(x is None for x in shapes) or any(x!=shapes[0] for x in shapes):
                    issues.append({"rt":"*","key":key,"text":"含专属字段或同名定义不同，跳过跨环境分发"});continue
                for rt,r in snap.items():
                    if ((rt,key) in blocked or "cfg" not in r or key in r["cfg"]["servers"]
                            or key in r.get("excludedMcp",[]) or (rt,"MCP",key) in dirty):continue
                    if r["format"]=="dsh" and not DSH_NAME.fullmatch(key):
                        issues.append({"rt":rt,"key":key,"text":"服务名不符合 DeepSeek Harness 要求"});continue
                    conf=encode_portable(shapes[0],r["format"])
                    add(rt,"MCP",key,{"enabled":True,"config":conf},None,"分发")
        if skills:
            candidates={}
            for rt,r in snap.items():
                for row in r["rows"]:
                    if row["type"]=="Skill":
                        candidates.setdefault(row["name"],[]).append((rt,row,r["files"][row["key"]]))
            for name,entries in candidates.items():
                if not any(row["enabled"] for _,row,_ in entries):continue
                if any((rt,"Skill",row["key"]) in dirty for rt,row,_ in entries):continue
                sources={f.parent for _,row,f in entries if row["enabled"] and f.name.lower()=="skill.md"}
                if any(row["enabled"] and f.name.lower()!="skill.md" for _,row,f in entries):
                    issues.append({"rt":"*","key":name,"text":"单文件 Skill 可在原环境管理，跨环境分发需要 SKILL.md 包"});continue
                occupied={f.parent for _,_,f in entries}
                missing=[]
                for rt,r in snap.items():
                    if r["status"]!="ready" or "files" not in r or any(a==rt for a,_,_ in entries):continue
                    if name in r.get("reserved",()):continue
                    dirs=self.specs[rt]["dirs"]
                    if "skills" not in dirs:continue
                    if self.specs[rt]["format"]=="dsh" and not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",name):
                        issues.append({"rt":rt,"key":name,"text":"Skill 名称不符合 DeepSeek Harness 要求"});continue
                    possible={root/name for group,root in dirs.items() if group.endswith("skills")}
                    if possible & occupied:continue
                    target=dirs["skills"]/name
                    if self.reserved_target(target,snap):continue
                    if target.exists() or target.is_symlink():
                        issues.append({"rt":rt,"key":name,"text":"目标技能目录已存在，跳过分发"});continue
                    occupied.add(target);missing.append((rt,target))
                if not missing and len(sources)<2:continue
                try:
                    protected=snap[entries[0][0]]["protected_paths"]
                    source=sorted(sources)[0];stamp=skill_tree(source,protected)
                    if any(skill_tree(p,protected)!=stamp for p in sources if p!=source):raise ValueError("同名技能包内容不同")
                    for rt,target in missing:
                        ops.append({"rt":rt,"type":"Skill","key":name,"verb":"分发","copy":(source,target,stamp)})
                except (OSError,ValueError) as err:issues.append({"rt":"*","key":name,"text":str(err)})
        token=secrets.token_urlsafe(20)
        now=time.monotonic()
        self.pending={k:v for k,v in list(self.pending.items())[-3:] if now-v[0]<=600}
        self.pending[token]=(now,snap,ops)
        public=self.public(snap)
        for r in public:r.pop("index",None)
        return {"token":token,"runtimes":public,"actions":[{k:o[k] for k in ("rt","type","key","verb")} for o in ops],"issues":issues}

    def write_mcp(self,rt,before,ops):
        path=self.specs[rt]["config"]
        if path.is_symlink():raise ValueError("目标是符号链接，请直接连接实际文件")
        current=load_config(self.specs[rt])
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
            if load_config(self.specs[rt])["sig"]!=before["sig"]:raise ValueError("写回前原配置发生变化")
            os.replace(temp,path)
        finally:
            Path(temp).unlink(missing_ok=True)

    def apply(self,token):
        plan=self.pending.pop(token,None)
        if not plan or time.monotonic()-plan[0]>600:raise ValueError("预览已过期，请重新同步")
        _,snap,ops=plan
        live=self.inspect() if ops else snap
        eligible_sources={path.parent for rec in live.values() for path in rec.get("files",{}).values()
                          if path.name.lower()=="skill.md"}
        live_commands={}
        for rec in live.values():
            for row in rec["rows"]:
                if row["type"]=="MCP" and row["enabled"]:
                    args=portable(row["config"],rec["format"])
                    if args is not None:live_commands.setdefault(row["key"],set()).add(tuple(args))
        done=[];errors=[]
        def report(batch,fn):
            try:
                fn()
                done.extend({k:o[k] for k in ("rt","type","key")} for o in batch)
            except (ValueError,OSError,TypeError) as err:
                errors.append({"rt":batch[0]["rt"],"key":", ".join(o["key"] for o in batch),"text":str(err)})
        for rt,r in snap.items():
            mcp=[]
            if live[rt]["status"]!="ready":continue
            for op in ops:
                if op["rt"]!=rt or op["type"]!="MCP":continue
                key=op["key"]
                if key in live[rt].get("excludedMcp",[]):continue
                if op["verb"]=="分发":
                    args=portable(op["desired"]["config"],r["format"])
                    if not args or live_commands.get(key)!={tuple(args)}:continue
                mcp.append(op)
            if mcp:report(mcp,lambda:self.write_mcp(rt,r["cfg"],mcp))
            for op in ops:
                if op["rt"]!=rt or op["type"]=="MCP":continue
                if "copy" in op:
                    source,target,_=op["copy"]
                    if source not in eligible_sources or self.reserved_target(target,live) or "files" not in live[rt]:continue
                    if any(source in p.parents for p in live[rt]["protected_paths"]):continue
                    report([op],lambda:copy_skill(*op["copy"]));continue
                if op["key"] not in live[rt].get("files",{}):continue
                def rename():
                    key=op["key"];old=op["old"];path=r["files"][key]
                    if not safe_file(path):raise ValueError("定义文件已移动")
                    a=path.stat()
                    if digest(canonical([key,old["enabled"],a.st_size,a.st_mtime_ns]).encode())!=old["rev"]:raise ValueError("定义文件已变更")
                    dest=path.with_name(path.name.removesuffix(MARK)+("" if op["desired"]["enabled"] else MARK))
                    # Link refuses to replace an existing destination on all platforms.
                    if os.name=="nt":
                        path.rename(dest);return
                    os.link(path,dest)
                    try:path.unlink()
                    except OSError:
                        dest.unlink();raise
                report([op],rename)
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
                       "dirs":{kind:root/kind for kind in ["skills","agents","commands","rules","hooks","plugins"]}}
    return specs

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
                            known_skills={}
                            detection["inventory"]=manager.public(manager.inspect(known_skills=known_skills))
                            detection["hostSkillSignatures"]=known_skills
                    return self.api(200,{"scope":"desktop",**detection})
                with manager.lock:
                    if self.path=="/api/plan":
                        value=manager.plan(args.get("edits",[]),args.get("share") is True,args.get("blocked",[]),args.get("skills") is True)
                    elif self.path=="/api/apply":
                        value=manager.apply(args["token"])
                    else:return self.api(404,{"error":"请求不存在"})
                self.api(200,{"scope":"desktop",**value})
            except (OSError,ValueError,KeyError,TypeError,IndexError) as err:
                self.api(400,{"error":str(err)})
    server=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    return server,f"http://127.0.0.1:{server.server_port}/#modu={secret}"

def main():
    parser=argparse.ArgumentParser(description="Modu 本机同步")
    parser.add_argument("--port",type=int,default=47635)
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
    server, url = start_server(frontend, specs, args.port)
    if args.no_browser:print(url)
    else:webbrowser.open(url)
    print("Modu 本机同步已启动。保持窗口开启，按 Ctrl+C 退出。")
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()

if __name__=="__main__":main()
