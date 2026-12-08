"""Build and smoke-test AMDb with the native PyInstaller bootloader."""
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main():
    system = platform.system()
    platform_name = {"Darwin": "macOS", "Linux": "Linux", "Windows": "Windows"}[system]
    cpu = {"AMD64": "x64", "x86_64": "x64", "arm64": "arm64"}.get(platform.machine(), platform.machine())
    version_line = next(line for line in (ROOT / "AMDb.py").read_text(encoding="utf-8").splitlines()
                        if line.startswith("VERSION_NUMBER = "))
    version = version_line.split("=", 1)[1].strip().strip('"')
    name = f"AMDb-{version}-{platform_name}-{cpu}"

    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
            "--onedir", "--name", "AMDb"]
    if system != "Linux":
        args += ["--windowed"]
    if system == "Darwin":
        args += ["--osx-bundle-identifier", "io.github.hamwisk.AMDb"]
    subprocess.run([*args, "AMDb.py"], cwd=ROOT, check=True)

    dist = ROOT / "dist"
    package = dist / ("AMDb.app" if system == "Darwin" else "AMDb")
    if system == "Darwin":
        executable = package / "Contents" / "MacOS" / "AMDb"
    else:
        executable = package / ("AMDb.exe" if system == "Windows" else "AMDb")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        env = {**os.environ, "AMDB_PROFILE_DIR": profile}
        if system == "Linux":
            env.setdefault("QT_QPA_PLATFORM", "offscreen")
        subprocess.run([str(executable), "--smoke-test"], cwd=profile, env=env, check=True, timeout=60)
        log = Path(profile) / "logs" / "main_log.log"
        if "Packaged startup check passed" not in log.read_text(encoding="utf-8"):
            raise RuntimeError("The frozen app did not complete its startup check.")

    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)
    if system == "Darwin":
        subprocess.run(["ditto", "-c", "-k", "--keepParent", str(package), str(artifacts / f"{name}.zip")],
                       check=True)
    elif system == "Linux":
        shutil.make_archive(str(artifacts / name), "gztar", root_dir=dist, base_dir=package.name)
    else:
        shutil.make_archive(str(artifacts / name), "zip", root_dir=dist, base_dir=package.name)


if __name__ == "__main__":
    main()
