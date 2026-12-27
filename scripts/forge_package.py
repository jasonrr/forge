"""Install Forge on macOS without a Git checkout. Also used by forge update."""
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import zipfile


def download(path, revision):
    subprocess.run(["curl", "-q", "-fsS", "--max-time", "180", "-o", str(path),
                    f"https://codeload.github.com/jasonrr/forge/zip/{revision}"], check=True)


def unpack(path, target, revision):
    prefix = f"forge-{revision}/"
    with zipfile.ZipFile(path) as archive:
        if archive.comment != revision.encode():
            raise ValueError("archive does not match the production commit")
        for entry in archive.infolist():
            name = entry.filename
            if not name.startswith(prefix) or ".." in name.split("/") or ".git" in name.split("/"):
                raise ValueError("unexpected archive path")
            if entry.is_dir():
                continue
            mode = entry.external_attr >> 16
            if mode & 0o170000 not in (0, 0o100000):
                raise ValueError("expected a regular file")
            dest = target / name[len(prefix):]
            if not dest.is_relative_to(target):
                raise ValueError("unexpected archive path")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(entry) as src, dest.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            if mode & 0o111:
                dest.chmod(0o755)
    for required in ("scripts/forge", "scripts/install.sh", "scripts/install.py", "scripts/forge_update.py",
                     "scripts/forge_package.py", "scripts/forge-requirements.json", "home/server.js", "home/save-document.py",
                     "engine/pyproject.toml", "engine/prompts/role-coder.md", "herdr/mods/forge-open/main.js"):
        if not (target / required).is_file():
            raise ValueError(f"incomplete release, missing {required}")
    if not os.access(target / "scripts/forge", os.X_OK):
        raise ValueError("release launcher is not executable")
    (target / ".forge-revision").write_text(revision + "\n")


def exchange(staged, app):
    # The standalone bootstrap never updates. The installed copy can reuse Home’s directory swap.
    swap = runpy.run_path(str(Path(__file__).resolve().parents[1] / "home/save-document.py"))["exchange"]
    swap(staged, app)


def install(app, revision, previous=None):
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("invalid production revision")
    app.parent.mkdir(parents=True, exist_ok=True)
    if previous is None and os.path.lexists(app):
        raise ValueError(f"{app} is occupied. Use the installed forge update command.")
    with tempfile.TemporaryDirectory(dir=app.parent) as tmp:
        path, staged = Path(tmp) / "forge.zip", Path(tmp) / "app"
        download(path, revision)
        unpack(path, staged, revision)
        if previous is None:
            staged.rename(app)
            return
        if app.is_symlink() or (app / ".git").exists() or (app / ".forge-revision").read_bytes() != (previous + "\n").encode():
            raise ValueError("installation changed during download")
        # Keep the old tree intact, including any local changes.
        backup = Path(tempfile.mkdtemp(prefix="previous-", dir=app.parent)) / "app"
        staged.rename(backup)
        exchange(backup, app)
        return backup


def main():
    if sys.platform != "darwin" or sys.argv[1:]:
        sys.exit("Run the Forge installer on macOS without arguments.")
    app = Path.home() / ".local/share/forge/app"
    if not os.path.lexists(app):
        ref = subprocess.check_output(["git", "ls-remote", "--refs",
                                       "https://github.com/jasonrr/forge.git", "refs/heads/production"],
                                      cwd="/", text=True, timeout=60,
                                      env={**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
                                           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                                           "GIT_TERMINAL_PROMPT": "0"})
        install(app, ref.partition("\t")[0])
    else:
        marker = app / ".forge-revision"
        if (app.is_symlink() or (app / ".git").exists() or marker.is_symlink() or not marker.is_file()
                or not re.fullmatch(rb"[a-f0-9]{40}\n", marker.read_bytes())):
            raise ValueError(f"{app} is occupied. No files replaced.")
    os.chdir(app)
    os.execl("/bin/bash", "bash", "scripts/install.sh")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, zipfile.BadZipFile, subprocess.SubprocessError) as exc:
        sys.exit(f"Forge installation failed: {exc}")
