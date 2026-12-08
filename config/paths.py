import os
import sys
from pathlib import Path


profile = os.environ.get("AMDB_PROFILE_DIR")
if profile:
    profile_dir = Path(profile).expanduser().resolve()
    data_dir = profile_dir
    CONFIG_FILE = str(profile_dir / "config.ini")
elif sys.platform == "win32":
    data_dir = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "AMDb"
    CONFIG_FILE = str(data_dir / "config.ini")
elif sys.platform == "darwin":
    data_dir = Path.home() / "Library" / "Application Support" / "AMDb"
    CONFIG_FILE = str(data_dir / "config.ini")
else:
    data_dir = Path.home() / ".local/share/amdb"
    CONFIG_FILE = str(Path.home() / ".config/amdb/config.ini")

DATA_PATH = str(data_dir / "assets")
LOG_PATH = str(data_dir / "logs/main_log.log")


def asset_path(name):
    return os.path.join(DATA_PATH, name)
