# 在 Rocky Linux 部署海龟汤

Docker Compose 同时启动 Nginx、应用和 MySQL。访问入口是 `http://服务器公网IP:9818/`，房间 WebSocket 也走这个入口。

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
git clone https://github.com/qyx-maker/hai-gui-tang.git
cd hai-gui-tang
test -f .env || install -m 600 .env.example .env
vi .env
sudo docker compose up -d --build
```

在 `.env` 里填写 `HAIGUITANG_API_KEY`。`--build` 会先从仓库里的 Dockerfile 构建应用和 Nginx 镜像，再启动容器。MySQL 镜像由 Compose 拉取，已有镜像时会复用。首次启动会自动创建数据库、导入题库并生成管理员密码。管理员默认用户名为 `admin`。在服务器本机查看 `sudo cat data/admin_password.txt`，首次登录后修改密码。

当前入口使用 HTTP。好友试玩时可先在阿里云安全组放行 **TCP 9818**，并按需要限制来源 IP。应用的 `8000` 和 MySQL 的 `3306` 都通过容器网络访问。注册申请默认开启，批准后才能登录。已有实例可检查 `.env` 中的 `HAIGUITANG_ALLOW_REGISTER`，设为 `0` 时只由管理员直接开号。

## 检查和更新

以下检查只读取状态。查看配置是否正常、容器是否健康，以及 Nginx 能否转发到应用：

```bash
sudo docker compose config --quiet
sudo docker compose ps
curl -fsS http://127.0.0.1:9818/healthz
```

三个容器应显示 `healthy`，健康接口返回 `"ok":true`。本机检查通过后，从自己电脑打开公网 IP 的 `9818`。登录并进房，可一起验证网页和 WebSocket。

更新时在项目目录执行 `git pull --ff-only`，然后重跑启动命令。容器重建会中断进行中的对局，账号、题库和战绩留在 `dbdata` 卷。需要暂停服务时运行 `sudo docker compose stop`，可再次运行启动命令恢复。

只更新应用代码时，可用 `sudo docker compose up -d --build --no-deps --wait app` 重建应用，然后执行 `sudo docker compose exec -T nginx nginx -s reload`，让 Nginx 重新解析应用容器的地址。数据库容器及其数据卷继续运行。
