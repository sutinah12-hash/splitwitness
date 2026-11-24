"""Build a deterministic single-file CLI with only Python's standard library."""

import io
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]


def main():
    payload = io.BytesIO()
    with ZipFile(payload, "w") as archive:
        def add(name, content):
            entry = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.compress_type = ZIP_DEFLATED
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, content)
        add("__main__.py", "from splitwitness.cli import main\nraise SystemExit(main())\n")
        add("LICENSE", (ROOT / "LICENSE").read_bytes())
        package = ROOT / "splitwitness"
        for path in sorted(package.rglob("*")):
            if path.is_file() and path.suffix in {".py", ".css", ".js", ".csv"}:
                add(path.relative_to(ROOT).as_posix(), path.read_bytes())
    out = ROOT / "dist" / "splitwitness.pyz"
    out.parent.mkdir(exist_ok=True)
    out.write_bytes(payload.getvalue())
    print(f"Built {out.name} ({out.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
