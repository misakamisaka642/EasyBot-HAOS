#!/bin/sh
set -eu

# Preserve the old add-on data directory exactly. LLBot 9.x's own supervisor
# chooses any newer release saved in this data volume.
mkdir -p /data/llbot
if [ -L /app/llbot/data ]; then
    if [ "$(readlink /app/llbot/data)" != /data/llbot ]; then
        echo "[LLBot] 数据目录的符号链接异常，已停止启动以保护数据" >&2
        exit 1
    fi
elif [ -d /app/llbot/data ]; then
    if [ -n "$(ls -A /app/llbot/data)" ]; then
        # The release normally has no data. Preserve any bundled data rather
        # than silently merge it with an existing user's files.
        if [ -z "$(ls -A /data/llbot)" ]; then
            cp -a /app/llbot/data/. /data/llbot/
        else
            mkdir -p /data/llbot-haos-recovery
            backup="$(mktemp -d /data/llbot-haos-recovery/bundled-data.XXXXXX)"
            cp -a /app/llbot/data/. "$backup/"
            echo "[LLBot] 内置数据已保存在 $backup"
        fi
    fi
    rm -rf /app/llbot/data
    ln -s /data/llbot /app/llbot/data
elif [ -e /app/llbot/data ]; then
    echo "[LLBot] 发现异常文件： /app/llbot/data" >&2
    exit 1
else
    ln -s /data/llbot /app/llbot/data
fi

export LLBOT_CONTAINER=1 LLBOT_DATA_DIR=/data/llbot
export LLBOT_WEBUI_HOST=0.0.0.0 LLBOT_WEBUI_PORT=1003
# Existing HA option; blank by default and never printed.
if [ -z "${NTQQ_ACCOUNT:-}" ] && [ -f /data/options.json ]; then
    account="$(python3 -c 'import json; v=json.load(open("/data/options.json")).get("auto_login_qq",""); print(v if isinstance(v,str) and v.isascii() and v.isdigit() else "")')"
    if [ -n "$account" ]; then export NTQQ_ACCOUNT="$account"; fi
fi

cd /app/llbot
echo "[LLBot] 官方初始版本 ${LLBOT_VERSION:-未知}；数据及运行时更新目录：/data/llbot"
echo "[LLBot] 网页管理面板：1003；启用 Milky 插件后使用端口 6103。"
# Do not force plugin installation at every boot: a failed online install
# must not prevent access to WebUI for management and recovery.
exec node --enable-source-maps ./llbot.js "$@"
