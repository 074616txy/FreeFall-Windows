"""Package a clean PyInstaller onedir build. Optional arguments: engine ZIP, model."""
import hashlib
from pathlib import Path
import shutil
import sys
from zipfile import ZipFile

root = Path(__file__).resolve().parent
app = root / "dist/FreeFall"
if not (app / "FreeFall.exe").is_file() or (app / "_internal/voice").exists():
    sys.exit("Build FreeFall.spec in a clean dist folder first.")
if len(sys.argv) not in (1, 3):
    sys.exit("Usage: python package.py [whisper-bin-x64.zip ggml-small-q5_1.bin]")
shutil.copytree(root / "licenses", app / "licenses", dirs_exist_ok=True)
shutil.copy2(root / "Quickstart.txt", app)


def archive(edition):
    name = root / f"FreeFall-Windows-0.2.2-{edition}-x64"
    shutil.make_archive(str(name), "zip", app.parent, app.name)


def check(path, expected):
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != expected:
            sys.exit(f"SHA256 mismatch for {path.name}")


archive("Lite")
if len(sys.argv) == 3:
    engine, model = map(Path, sys.argv[1:])
    check(engine, "ecca07b277d943e9b9f4712856a144b857271a6b333104e511e1988e80db582b")
    check(model, "ae85e4a935d7a567bd102fe55afc16bb595bdb618e11b2fc7591bc08120411bb")
    target = app / "_internal/voice/engine/Release"
    target.mkdir(parents=True)
    with ZipFile(engine) as z:
        for item in z.namelist():
            name = Path(item).name
            if name in ("SDL2.dll", "whisper.dll", "whisper-cli.exe") or (
                name.startswith("ggml") and name.endswith(".dll")
            ):
                (target / name).write_bytes(z.read(item))
    shutil.copyfile(model, target.parent.parent / "ggml-small-q5_1.bin")
    archive("Full")


