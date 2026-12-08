# config/config_handler.py
import configparser
from copy import deepcopy
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


class ConfigHandler:
    def __init__(self, config_file):
        self.config = configparser.ConfigParser()
        self.config_file = config_file
        self.load_config()

    def load_config(self):
        self.config.read(self.config_file)

    def get_config_option(self, section, option, default=None):
        try:
            return self.config.get(section, option)
        except (configparser.NoOptionError, configparser.NoSectionError):
            return default if default is not None else None

    def save_config(self):
        self._write(self.config)

    def _write(self, config):
        temporary = None
        try:
            with NamedTemporaryFile(mode="w", dir=Path(self.config_file).parent, delete=False) as output:
                temporary = Path(output.name)
                config.write(output)
            os.replace(temporary, self.config_file)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def set_config_options(self, sections):
        updated = deepcopy(self.config)
        for section, options in sections.items():
            if not updated.has_section(section):
                updated.add_section(section)
            for option, value in options.items():
                updated.set(section, option, str(value).replace("%", "%%"))
        self._write(updated)
        self.config = updated

    def set_config_option(self, section, option, value):
        self.set_config_options({section: {option: value}})
