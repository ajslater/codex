"""Servestatic setup functions."""

import re

# Tied to Vite's defaults, which frontend/vite.config.ts leaves alone: it writes
# to assets/ (build.assetsDir) and names every file there name-hash.ext. A name
# anywhere else can only look hashed: "maskable" did, so browsers kept the old
# icon for good.
IMF_RE = re.compile(r"^/static/assets/.+[.-][0-9a-zA-Z_-]{8,12}\..+$")


def immutable_file_test(_path, url):
    """For django-vite."""
    # e.g. /static/assets/main-v27iCyoy.js
    return IMF_RE.match(url)
