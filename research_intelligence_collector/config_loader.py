import yaml
from pathlib import Path
import os


class ConfigError(Exception):
    pass


def load_config():
    base_dir = Path(__file__).resolve().parent.parent
    config_path = os.path.join(base_dir, "config.yaml")
    if not os.path.exists(config_path):
        raise ConfigError(f"[!] Config file not found: {config_path}")
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    if not isinstance(config, dict):
        raise ConfigError("[!] Invalid config file format")
    _validate(config)
    return config


def _validate(config):
    required = {
        "crossref": ["mailto"],
        "openalex": ["api_key"],
        "postgres": ["host", "port", "dbname", "user", "password"],
        "search": ["max_results_per_query", "terms_file"],
    }
    for section, keys in required.items():
        if section not in config or not isinstance(config[section], dict):
            raise ConfigError(f"[!] Missing section in config: {section}")
        for key in keys:
            value = config[section].get(key)
            if value is None or str(value).strip() == "" or str(value).startswith("TU_"):
                raise ConfigError(f"[!] Missing or placeholder value: {section}.{key}")
