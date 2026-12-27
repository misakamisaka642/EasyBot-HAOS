#!/usr/bin/env python3
"""Seed, persist and optionally replace the original Linux x64 EasyBot runtime.

Private HA data directories remain unchanged. Only an explicitly selected
official ZIP can replace the executable files; old runtimes are retained.
"""
from pathlib import Path, PurePosixPath
import hashlib
import json
import os
import shutil
import stat
import tempfile
import zipfile

PROGRAMS = ("EasyBot", "EasyBot.WebUI", "EasyBot.WebUI.Updater")
REQUIRED = PROGRAMS + ("ClearScriptV8.linux-x64.so", "libe_sqlite3.so", "libSkiaSharp.so")
MAX_UNPACKED = 2 * 1024**3
MAX_FILES = 20_000


def message(text):
    print("[EasyBot HAOS] " + text, flush=True)


def exists(path):
    return path.exists() or path.is_symlink()


def atomic_text(path, text):
    fd, name = tempfile.mkstemp(prefix="." + path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def require_x64(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("缺少原版可执行文件：" + path.name)
    with path.open("rb") as f:
        header = f.read(20)
    if len(header) != 20 or header[:6] != b"\x7fELF\x02\x01" or header[18:20] != b"\x3e\x00":
        raise ValueError(path.name + " 不是 Linux x86-64 ELF 文件")


def validate_runtime(root):
    for name in REQUIRED:
        require_x64(root / name)
    if not (root / "lib").is_dir():
        raise ValueError("缺少 EasyBot lib 目录")
    for name in PROGRAMS:
        path = root / name
        path.chmod(path.stat().st_mode | 0o755)


def recovery_dir(data, prefix):
    base = data / "easybot-recovery"
    base.mkdir(exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=prefix + "-", dir=base))


def preserve(path, data):
    dest = recovery_dir(data, "preserved") / path.name
    path.rename(dest)
    message("已保留冲突文件或目录：" + str(dest))


def ensure_dir_link(runtime, name, target, data):
    source = runtime / name
    target.mkdir(parents=True, exist_ok=True)
    if source.is_symlink():
        if source.resolve() == target.resolve():
            return
        preserve(source, data)
    elif source.is_dir():
        if any(source.iterdir()) and not any(target.iterdir()):
            shutil.copytree(source, target, dirs_exist_ok=True)
        # Keep a copy of any real directory rather than erasing its contents.
        if any(source.iterdir()):
            preserve(source, data)
        else:
            source.rmdir()
    elif exists(source):
        preserve(source, data)
    source.symlink_to(target, target_is_directory=True)


def ensure_config_link(runtime, data, default):
    config = data / "config" / "appsettings.json"
    config.parent.mkdir(exist_ok=True)
    if not exists(config):
        shutil.copy2(default, config)
        message("已初始化 HA 兼容配置（仅在不存在时）")
    if not config.is_file():
        raise ValueError("现有持久化 appsettings.json 不是普通文件")
    source = runtime / "appsettings.json"
    if source.is_symlink() and source.resolve() == config.resolve():
        return
    if exists(source):
        preserve(source, data)
    source.symlink_to(config)


def prepare_links(runtime, data, default):
    for name in ("appdata", "logs"):
        ensure_dir_link(runtime, name, data / name, data)
    ensure_config_link(runtime, data, default)


def safe_extract(archive, root):
    total = 0
    seen = set()
    with zipfile.ZipFile(archive) as z:
        if len(z.infolist()) > MAX_FILES:
            raise ValueError("ZIP 文件条目过多")
        for entry in z.infolist():
            # Windows path separators and symlinks are not accepted.
            raw = entry.filename
            path = PurePosixPath(raw)
            if (not raw or "\\" in raw or path.is_absolute() or ".." in path.parts or
                not path.parts or ":" in path.parts[0] or "\x00" in raw):
                raise ValueError("不安全的 ZIP 条目：" + raw)
            if path in seen:
                raise ValueError("重复 ZIP 条目：" + raw)
            seen.add(path)
            typ = stat.S_IFMT(entry.external_attr >> 16)
            if typ not in (0, stat.S_IFREG, stat.S_IFDIR):
                raise ValueError("不支持的 ZIP 条目：" + raw)
            total += entry.file_size
            if total > MAX_UNPACKED:
                raise ValueError("ZIP 解压大小超过 2 GiB 上限")
            target = root.joinpath(*path.parts)
            if entry.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(entry) as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
                mode = (entry.external_attr >> 16) & 0o755
                target.chmod(mode or 0o644)


def find_release(root):
    candidates = [p.parent for p in root.rglob("EasyBot") if p.is_file()]
    matches = [p for p in candidates if all((p / n).is_file() for n in REQUIRED)]
    if len(matches) != 1:
        raise ValueError("请选择官方 EasyBot Linux x64 ZIP（非 Windows 或源码包）")
    validate_runtime(matches[0])
    return matches[0]


def file_sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for data in iter(lambda: f.read(1024 * 1024), b""):
            h.update(data)
    return h.hexdigest()


def recover_interrupted_swap(data, runtime):
    pending = data / ".easybot-runtime-swap"
    if not pending.exists():
        return
    path = Path(pending.read_text(encoding="utf-8").strip())
    # Only paths written by this script under its private recovery directory.
    if path.parent.parent != data / "easybot-recovery" or path.name != "runtime":
        raise ValueError("恢复记录无效")
    if not exists(runtime) and path.is_dir():
        path.rename(runtime)
        message("已恢复上次中断更新前的程序")
    if not runtime.is_dir():
        raise ValueError("更新中断，请恢复 HA 备份")
    pending.unlink()


def import_zip(data, runtime, public_config, filename, default):
    if not filename:
        return
    # Explicit filename, not a URL or path; read-only mapping of own app config.
    if Path(filename).name != filename or "\\" in filename or not filename.lower().endswith(".zip"):
        raise ValueError("update_zip 只能填写 ZIP 文件名")
    archive = public_config / filename
    if not archive.is_file() or archive.is_symlink():
        raise ValueError("在该应用的公共配置目录中未找到更新 ZIP")
    digest = file_sha(archive)
    done = data / ".easybot-last-import-sha256"
    if done.is_file() and done.read_text(encoding="utf-8").strip() == digest:
        return
    with tempfile.TemporaryDirectory(prefix=".easybot-update-", dir=data) as folder:
        stage = Path(folder)
        safe_extract(archive, stage)
        new = find_release(stage)
        # Inbound distribution defaults must not overwrite persistent user data.
        # Discard only appdata/logs/config included in the fresh ZIP, not our data.
        for name in ("appdata", "logs", "appsettings.json"):
            path = new / name
            if path.is_dir():
                shutil.rmtree(path)
            elif exists(path):
                path.unlink()
        prepare_links(new, data, default)
        old = recovery_dir(data, "runtime") / "runtime"
        pending = data / ".easybot-runtime-swap"
        atomic_text(pending, str(old))
        runtime.rename(old)
        try:
            new.rename(runtime)
        except Exception:
            old.rename(runtime)
            pending.unlink()
            raise
        atomic_text(done, digest)
        pending.unlink()
        message("已导入官方 ZIP：" + filename)
        message("已保留上一版本运行目录：" + str(old))


def install_seed(data, runtime, seed, version, default):
    """HA 仓库升级：先验证新版，保留现有程序，原子切换，绝不覆盖用户数据。"""
    with tempfile.TemporaryDirectory(prefix=".easybot-seed-", dir=data) as folder:
        staged = Path(folder) / "runtime"
        shutil.copytree(seed, staged)
        validate_runtime(staged)
        prepare_links(staged, data, default)
        if exists(runtime):
            old = recovery_dir(data, "ha-upgrade") / "runtime"
            pending = data / ".easybot-runtime-swap"
            atomic_text(pending, str(old))
            runtime.rename(old)
            try:
                staged.rename(runtime)
            except Exception:
                old.rename(runtime)
                pending.unlink()
                raise
            pending.unlink()
            message("已保留上一版本程序：" + str(old))
        else:
            staged.rename(runtime)
    atomic_text(data / ".easybot-ha-version", version + "\n")
    message("已安装 HA 仓库对应的官方版本：" + version)


def prepare(data, seed, default, public_config):
    data.mkdir(parents=True, exist_ok=True)
    runtime = data / "easybot-runtime"
    recover_interrupted_swap(data, runtime)
    version = os.environ.get("EASYBOT_VERSION", "unknown")
    marker = data / ".easybot-ha-version"
    previous = marker.read_text(encoding="utf-8").strip() if marker.is_file() else ""
    if not exists(runtime):
        if (data / ".easybot-runtime-seeded").exists():
            raise ValueError("已初始化的运行目录缺失，请恢复 HA 备份")
        install_seed(data, runtime, seed, version, default)
    elif runtime.is_symlink() or not runtime.is_dir():
        raise ValueError("持久化运行目录异常")
    elif previous != version:
        # 由 HA 更新的镜像版本变更时，采用新镜像中的官方程序。
        # 原有程序在 recovery 中保存；配置和数据库不会覆盖。
        install_seed(data, runtime, seed, version, default)
    # If an automatic update has partially failed, do not overwrite program files.
    # The explicit ZIP import can still repair the old incomplete program.
    atomic_text(data / ".easybot-runtime-seeded", "1\n")
    options = data / "options.json"
    filename = json.loads(options.read_text(encoding="utf-8")).get("update_zip", "") if options.is_file() else ""
    if filename:
        try:
            import_zip(data, runtime, public_config, filename, default)
        except Exception as exc:
            message("未应用 ZIP 更新，已保留原程序：" + str(exc))
            recover_interrupted_swap(data, runtime)
    validate_runtime(runtime)
    prepare_links(runtime, data, default)
    return runtime


if __name__ == "__main__":
    prepare(Path("/data"), Path("/opt/easybot-image"), Path("/opt/easybot-default-appsettings.json"), Path("/config"))
