"""Build the offline page and a reproducible runtime ZIP using the standard library."""
import argparse
import base64
from io import BytesIO
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
SCRIPT_TAG = re.compile(r'<script src="\./([\w.-]+\.js)" defer></script>')


def read_text(path):
    return path.read_text(encoding="utf-8")


def page():
    template = read_text(WEB / "index.html")
    names = SCRIPT_TAG.findall(template)
    if not names or len(names) != len(set(names)):
        raise ValueError("Expected one deferred script tag per frontend module")
    scripts = "\n".join(read_text(WEB / name) for name in names)
    bridge = read_text(ROOT / "modu_sync.py")
    for source in (scripts, bridge):
        if "</script" in source.lower():
            raise ValueError("Embedded source contains a closing script tag")

    template = SCRIPT_TAG.sub("", template)
    css = read_text(WEB / "styles.css")
    template = template.replace('<link rel="stylesheet" href="./styles.css">', f"<style>{css}</style>")
    template = template.replace("</head>", f'<script type="text/plain" id="native-helper">{bridge}</script></head>')
    template = template.replace("</body>", f"<script>\n{scripts}\n</script></body>")
    assets = [WEB / "mark.svg", *sorted((WEB / "runtime-icons").glob("*")),
              *sorted((WEB / "extension-icons").glob("*.svg"))]
    for asset in assets:
        reference = "./" + asset.relative_to(WEB).as_posix()
        mime = {".svg": "image/svg+xml", ".png": "image/png"}[asset.suffix]
        data = read_text(asset).encode("utf-8") if asset.suffix == ".svg" else asset.read_bytes()
        template = template.replace(reference, f"data:{mime};base64," + base64.b64encode(data).decode("ascii"))
    return template.encode("utf-8")


def zip_member(archive, name, content):
    info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    archive.writestr(info, content, compress_type=ZIP_DEFLATED, compresslevel=9)


def write_artifact(path, content):
    if path.is_file() and path.read_bytes() == content:
        return
    with NamedTemporaryFile(dir=path.parent, delete=False) as staged:
        staged_path = Path(staged.name)
        try:
            staged.write(content)
        except OSError:
            staged.close()
            staged_path.unlink(missing_ok=True)
            raise
    try:
        os.replace(staged_path, path)
    finally:
        staged_path.unlink(missing_ok=True)


def build(output):
    output.mkdir(parents=True, exist_ok=True)
    html = page()
    bundle = BytesIO()
    with ZipFile(bundle, "w") as archive:
        zip_member(archive, "Modu.html", html)
        for name in ("modu_sync.py", "Start-Modu.cmd", "modu-runtimes.example.json", "README.md", "README.en.md", "CONTRIBUTING.md", "LICENSE"):
            content = read_text(ROOT / name)
            if name.endswith(".cmd"):
                content = content.replace("\n", "\r\n")
            zip_member(archive, name, content.encode("utf-8"))
    write_artifact(output / "Modu.html", html)
    write_artifact(output / "Modu-Sync.zip", bundle.getvalue())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    output = parser.parse_args().output.resolve()
    build(output)
    print(f"Built {output / 'Modu.html'} and {output / 'Modu-Sync.zip'}")
