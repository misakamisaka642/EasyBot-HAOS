#!/bin/sh
set -eu
# Original config/database/logs stay at their old HA paths. The program itself
# now lives on the same persistent volume so the official updater can change it.
python3 /prepare_runtime.py
cd /opt/easybot
echo "[EasyBot] 通过 Box64 启动原版 EasyBot；持久化运行目录：/data/easybot-runtime"
exec /usr/local/bin/box64 /opt/easybot/EasyBot
