# 在 Rocky Linux 部署海龟汤

Docker Compose 同时启动 Nginx、应用和 MySQL。访问入口是 `http://服务器公网IP:9818/`，房间 WebSocket 也走这个入口。

## 发布来源与回滚

这套规则适用于所有服务器，包括使用独立 Compose 配置的 WawaNode 试玩服。

### WawaNode 一键发布

在试玩服务器执行下面一条命令。它会刷新发布脚本、拉取 GitHub `main`、用实际提交 SHA 构建镜像、备份 MySQL，只切换应用容器。应用启动或资源验收失败时，脚本会尝试恢复上一版 Compose 配置及应用镜像。

```bash
cd /opt/haiguitang-docker && curl -fsSL https://raw.githubusercontent.com/qyx-maker/hai-gui-tang/main/deploy/wawanode-release.sh -o wawanode-release.sh && bash wawanode-release.sh
```

切换前按流程审批，切换会让房间短暂重连。如果脚本发现房间有连接，会先停止切换。需要指定版本时，在 `bash wawanode-release.sh` 后加完整 SHA。确实要在房间有连接时切换，可额外传入 `--allow-active`。

### 手动发布步骤

1. 确认改动通过验证并已推送到 GitHub。记录待发布的完整提交 SHA。GitHub 上缺少该提交时，先完成推送再发布。
2. 在目标服务器从 GitHub 拉取 `main`，核对待发布 SHA 可从该分支追溯，使用干净的独立检出目录构建。禁止从开发机上传源码、补丁或镜像替代这一步。
3. 应用镜像以提交 SHA 标记。切换前核对并保留当前容器的镜像及 Compose 配置，涉及数据库变更时保留已校验的一致性备份。等进行中的对局结束后再切换，切换后核验公网入口、应用和数据库健康状态。发布记录写明 SHA、镜像和回滚入口，失败时恢复旧镜像和配置。

以下命令在目标服务器准备构建目录。将 `RELEASE_SHA` 设为已经核对的完整 GitHub 提交 SHA。每次使用一个新目录。

```bash
git clone --no-checkout https://github.com/qyx-maker/hai-gui-tang.git release-source &&
  git -C release-source merge-base --is-ancestor "${RELEASE_SHA:?请设置已发布的提交 SHA}" origin/main &&
  git -C release-source checkout --detach "$RELEASE_SHA" &&
  test "$(git -C release-source rev-parse HEAD)" = "$RELEASE_SHA" &&
  test -z "$(git -C release-source status --porcelain --untracked-files=all)"
```

以上命令成功后，`release-source` 才可用于构建。WawaNode 在该目录构建应用镜像，在现有部署目录切换镜像标签。通用 Compose 安装使用下方步骤。

## 首次安装 Git 和 Docker

以下命令会在 Rocky Linux 上安装 Git、Docker Engine 和 Compose 插件，并启动 Docker。已有可用的 Docker Compose 时可以直接拉代码。

```bash
sudo dnf install -y git dnf-plugins-core
sudo dnf config-manager --add-repo https://download.docker.com/linux/rhel/docker-ce.repo
sudo dnf install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
```

[Rocky Linux Docker 安装说明](https://docs.rockylinux.org/gemstones/containers/docker/)

## 启动游戏

在服务器上运行：

```bash
cd release-source
test -f .env || install -m 600 .env.example .env
vi .env
sudo HAIGUITANG_IMAGE_TAG="${RELEASE_SHA:?请设置已发布的提交 SHA}" docker compose up -d --build
```

在 `.env` 里填写 `HAIGUITANG_API_KEY`，并将 `HAIGUITANG_IMAGE_TAG` 设为此次发布的完整 SHA，供后续 Compose 操作使用。`--build` 会先从仓库里的 Dockerfile 构建应用和 Nginx 镜像，再启动容器。MySQL 镜像由 Compose 拉取，已有镜像时会复用。首次启动会自动创建数据库、导入题库并生成管理员密码。管理员默认用户名为 `admin`。在服务器本机查看 `sudo cat data/admin_password.txt`，首次登录后修改密码。

当前入口使用 HTTP。好友试玩时可先在阿里云安全组放行 **TCP 9818**，并按需要限制来源 IP。应用的 `8000` 和 MySQL 的 `3306` 都通过容器网络访问。注册申请默认开启，批准后才能登录。已有实例可检查 `.env` 中的 `HAIGUITANG_ALLOW_REGISTER`，设为 `0` 时只由管理员直接开号。

## 检查和更新

以下检查只读取状态。查看配置是否正常、容器是否健康，以及 Nginx 能否转发到应用：

```bash
sudo docker compose config --quiet
sudo docker compose ps
curl -fsS http://127.0.0.1:9818/healthz
```

三个容器应显示 `healthy`，健康接口返回 `"ok":true`。本机检查通过后，从自己电脑打开公网 IP 的 `9818`。登录并进房，可一起验证网页和 WebSocket。

更新时按发布来源与回滚规则准备对应 SHA 的源码，构建后在现有 Compose 项目中切换应用镜像。容器重建会中断进行中的对局，账号、题库和战绩留在 `dbdata` 卷。需要暂停服务时运行 `sudo docker compose stop`，可再次运行启动命令恢复。

只更新应用时，在新的发布检出目录用 `sudo docker build -t "haiguitang:${RELEASE_SHA:?}" .` 构建镜像。回到现有部署目录，使用支持 `HAIGUITANG_IMAGE_TAG` 的 Compose 配置，设置 `HAIGUITANG_IMAGE_TAG` 为该 SHA，再运行 `sudo HAIGUITANG_IMAGE_TAG="$RELEASE_SHA" docker compose up -d --no-deps --wait app`。随后执行 `sudo docker compose exec -T nginx nginx -s reload`，让 Nginx 重新解析应用容器的地址。数据库容器及其数据卷继续运行。
