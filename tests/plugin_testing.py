"""What the Python plugins' tests (plugins/*/test_*.py) share: loading a plugin's script,
and images to run it on. Each plugin runs against the real artwork_plugin_sdk: the one of
the oldest SDK its engines.sdk allows, downloaded once from its sdk-vX.Y.Z tag in the app's
repository into .local/python-sdk/, as CI does; or, after make sdk-local, the local app's,
like the Rust plugins."""

import importlib.util
import json
import os
import re
import sys
import tomllib
import unittest
import urllib.request
from pathlib import Path

from tests.repo import ROOT, plugin_index

SDK_URL = "https://raw.githubusercontent.com/bzhmaddog/artwork-creator-app/sdk-v{version}/plugin-sdk/python/artwork_plugin_sdk.py"
SDK_CACHE = ROOT / ".local" / "python-sdk"


def local_sdk():
    """The Python SDK of the app checkout make sdk-local points at (.cargo/config.toml), or None."""
    config = ROOT / ".cargo" / "config.toml"
    if not config.is_file():
        return None
    for folder in tomllib.loads(config.read_text(encoding="utf-8")).get("paths", []):
        sdk = Path(folder) / "python" / "artwork_plugin_sdk.py"
        if sdk.is_file():
            return sdk
    return None


def released_sdk(version):
    """artwork_plugin_sdk.py of SDK version, from its sdk-vX.Y.Z tag, downloaded once."""
    path = SDK_CACHE / f"sdk-v{version}" / "artwork_plugin_sdk.py"
    if not path.is_file():
        url = SDK_URL.format(version=version)
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                text = r.read()
        except OSError as e:
            raise RuntimeError(f"Python SDK {version} not found at {url} ({e}): is sdk-v{version} tagged?") from e
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(f"{path.name}.{os.getpid()}.part")
        part.write_bytes(text)
        part.replace(path)
    return path


_modules: dict[Path, object] = {}


def sdk_for(script):
    """The SDK module a plugin's script runs against (see the module's docstring)."""
    path = local_sdk()
    if path is None:
        manifest = json.loads((Path(script).parent / "plugin.json").read_text(encoding="utf-8"))
        path = released_sdk(plugin_index.lower_bound(manifest["engines"]["sdk"]))
    if path not in _modules:
        spec = importlib.util.spec_from_file_location("artwork_plugin_sdk", path)
        assert spec and spec.loader, path
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _modules[path] = module
    return _modules[path]


def load_plugin(path):
    """The module of a plugin's script, with its SDK (sdk_for) importable."""
    path = Path(path)
    sys.modules["artwork_plugin_sdk"] = sdk_for(path)
    spec = importlib.util.spec_from_file_location(f"plugin_{path.stem}", path)
    assert spec and spec.loader, path
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except ModuleNotFoundError as e:
        # A dependency the script declares (its PEP 723 block) that isn't installed skips
        # its tests; any other missing module is an error. CI installs them all.
        if (e.name or "").split(".")[0] not in declared_modules(path):
            raise
        raise unittest.SkipTest(
            f"{path.name} needs {e.name}: pip install $(python3 scripts/plugin_index.py dependencies)"
        ) from e
    return module


def declared_modules(path):
    """Import names of a script's declared dependencies, taken as their package names (numpy),
    so one whose module is named otherwise (pillow: PIL) is an error when missing, not skipped."""
    names = (re.split(r"[^A-Za-z0-9._-]", d, maxsplit=1)[0] for d in plugin_index.pep723_dependencies(path))
    return {n.lower().replace("-", "_") for n in names if n}


class Image:
    def __init__(self, width, height, pixels=None):
        self.width, self.height = width, height
        self.pixels = bytearray(pixels if pixels is not None else bytes(width * height * 4))

    def pixel(self, x, y):
        i = (y * self.width + x) * 4
        return tuple(self.pixels[i : i + 4])


def gradient(width=64, height=4, alpha=255):
    """Every channel value once per row, with a constant alpha."""
    px = bytearray()
    for y in range(height):
        for x in range(width):
            v = (x * 4 + y) % 256
            px += bytes((v, 255 - v, (v * 7) % 256, alpha))
    return Image(width, height, px)
