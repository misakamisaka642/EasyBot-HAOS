ARG BUILD_FROM=ghcr.io/home-assistant/aarch64-base-debian:bookworm
FROM ${BUILD_FROM} AS box64-build
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git cmake make gcc g++ python3 \
 && git clone --depth=1 https://github.com/ptitSeb/box64.git /src/box64 \
 && cmake -S /src/box64 -B /src/box64/build -DARM_DYNAREC=ON -DCMAKE_BUILD_TYPE=Release \
 && cmake --build /src/box64/build -j2 \
 && cmake --install /src/box64/build \
 && test -x /usr/local/bin/box64

ARG BUILD_FROM=ghcr.io/home-assistant/aarch64-base-debian:bookworm
FROM ${BUILD_FROM}
ARG DOTNET_VERSION=8.0.28
ARG EASYBOT_VERSION=2.3.0-dev.1
ENV EASYBOT_VERSION=${EASYBOT_VERSION}
RUN dpkg --add-architecture amd64 \
 && apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl python3 tini sed procps \
    libc6:amd64 libgcc-s1:amd64 libstdc++6:amd64 zlib1g:amd64 libssl3:amd64 libicu72:amd64 \
    libfontconfig1:amd64 libfreetype6:amd64 libpng16-16:amd64 libjpeg62-turbo:amd64 \
 && rm -rf /var/lib/apt/lists/*
COPY --from=box64-build /usr/local/bin/box64 /usr/local/bin/box64
COPY run.sh /run.sh
COPY appsettings.haos.json /opt/easybot-default-appsettings.json
COPY prepare_runtime.py /prepare_runtime.py
COPY extract_release.py /extract_release.py
# 从官方服务器获取原版 Linux x64 发行包，不在仓库分发程序二进制。
RUN curl -fL --retry 4 "https://files.inectar.cn/d/easybot/dev/${EASYBOT_VERSION}/linux-x64/easybot-dev-linux-x64-${EASYBOT_VERSION}.zip" -o /tmp/easybot.zip \
 && python3 /extract_release.py /tmp/easybot.zip /opt/easybot-image \
 && rm -f /tmp/easybot.zip
COPY bash-shim /usr/local/sbin/bash-shim
RUN chmod +x /run.sh /usr/local/sbin/bash-shim /opt/easybot-image/EasyBot /opt/easybot-image/EasyBot.WebUI /opt/easybot-image/EasyBot.WebUI.Updater \
 && ln -s /data/easybot-runtime /opt/easybot \
 && mv /bin/bash /bin/bash.real \
 && ln -s /usr/local/sbin/bash-shim /bin/bash \
 && mkdir -p /opt/dotnet-x64 \
 && curl -fL --retry 4 "https://builds.dotnet.microsoft.com/dotnet/aspnetcore/Runtime/${DOTNET_VERSION}/aspnetcore-runtime-${DOTNET_VERSION}-linux-x64.tar.gz" -o /tmp/dotnet.tar.gz \
 && tar -xzf /tmp/dotnet.tar.gz -C /opt/dotnet-x64 \
 && rm -f /tmp/dotnet.tar.gz
ENV DOTNET_ROOT=/opt/dotnet-x64
ENV DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=0
ENV BOX64_LD_LIBRARY_PATH=/opt/easybot:/opt/dotnet-x64:/opt/dotnet-x64/shared/Microsoft.NETCore.App/8.0.28:/opt/dotnet-x64/shared/Microsoft.AspNetCore.App/8.0.28:/usr/lib/x86_64-linux-gnu:/lib/x86_64-linux-gnu
ENV LD_LIBRARY_PATH=/opt/easybot:/opt/dotnet-x64/shared/Microsoft.NETCore.App/8.0.28:/opt/dotnet-x64/shared/Microsoft.AspNetCore.App/8.0.28:/usr/lib/x86_64-linux-gnu:/lib/x86_64-linux-gnu
ENV ASPNETCORE_ENVIRONMENT=Production
ENV EASYBOT_ENABLE_DOCKER_MODE=true
ENTRYPOINT ["/usr/bin/tini","--","/run.sh"]
