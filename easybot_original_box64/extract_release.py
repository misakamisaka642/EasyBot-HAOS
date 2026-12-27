#!/usr/bin/env python3
"""校验官方发行包并提取 Linux x64 程序，不执行下载的文件。"""
from pathlib import Path
import shutil
import sys
import tempfile
from prepare_runtime import find_release, safe_extract

with tempfile.TemporaryDirectory(prefix="easybot-release-") as folder:
    root = Path(folder)
    safe_extract(Path(sys.argv[1]), root)
    release = find_release(root)
    shutil.copytree(release, Path(sys.argv[2]))
