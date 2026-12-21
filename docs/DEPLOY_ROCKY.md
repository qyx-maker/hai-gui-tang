# 在 Rocky Linux 部署海龟汤

Codex 和 DSH 负责开发、验收并交付 GitHub 提交。**是否上线由你决定，在服务器上由你执行。** 新安装、日常更新和回滚使用同一个仓库脚本。

## 夜班总机分支

应用初始化时通过现有元数据创建 night_saves 表，未修改原病区数据。沿用现有数据库和模型配置。代理应允许 `/ws/night` 升级为 WebSocket。班次保存在进程内，同班玩家需要连到同一应用进程。重启后从个人交接记录另开班次。美术原图在构建后是公开静态资源，正式发布前核对授权。此项未在线上验收。

## 按题分级版本的首次更新

启动时创建 independent_trials 表，将账号和房间的 pending 状态迁移为 active。保留拒绝、关闭和封禁状态。旧程序回滚不会撤销数据迁移，且不能识别新分级。需要回到旧版时，应先隔离流量并恢复匹配版本的数据库备份。新图片随应用镜像中的 server/scenes 打包，不可配置为公开静态目录。

## 日常发布两步

在服务器的源码检出目录执行：

```bash
git pull --ff-only
bash deploy/manage.sh update
```

这是应用变更。发布前先按流程确认审批，等对局结束再切换。应用重建会中断内存对局。MySQL 容器和数据卷继续运行。应用或资源验收失败时，脚本会尝试恢复切换前的应用镜像；数据库备份会保留。

脚本以已检出的 `HEAD` 构建镜像，拒绝有未提交改动的源码目录。需要确认正在上线的版本时，在第二步使用 `bash deploy/manage.sh update --sha 完整提交SHA`。脚本不会执行 Git 拉取或克隆。

构建完成后，脚本在无网络的只读容器里导入应用，使用单独的内存 SQLite 地址。正式数据库配置只在应用容器启动时生效。导入检查失败时，可用 `status` 核对仍在运行的镜像和健康状态。

## WawaNode 现有实例迁移

如果服务器还没有固定的 Git 源码目录，一次性建一个：

```bash
git clone --branch main https://github.com/qyx-maker/hai-gui-tang.git /opt/haiguitang-source
```

此后在 `/opt/haiguitang-source` 执行上面的两步。脚本在源码目录内运行 Git，兼容 WawaNode 的旧 Git。脚本会识别 `/opt/haiguitang-docker` 下已有的 `compose.yaml` 和 `dc`，复用现有容器、TLS 证书和 MySQL 数据卷。不同目录可用 `HGT_DEPLOY_DIR` 指定。HTTPS 地址或证书不同，可配置 `HGT_HEALTH_URL` 和 `HGT_TLS_CERT`。

新脚本的应用镜像由部署目录下的 `.hgt-deploy/app.compose.yaml` 管理。日常维护用仓库脚本，以便状态查询和回滚都使用同一份镜像配置。不要把运行目录的旧 Compose 镜像字段当作当前版本。

## 首次部署新服务器

准备 Git、Docker Engine、Compose 和支持 `buildx prune --max-used-space` 的 Buildx 插件，以及 `bash`、`curl`、`flock`（util-linux）、`ss`（iproute）、`tar`、`gzip` 和 `sha256sum`。源码只需克隆一次。

在源码目录从 `.env.example` 创建权限为 600 的 `.env`，设置模型 API 密钥、初始管理员账号和独立的 MySQL 密码。首次启动使用：

```bash
git pull --ff-only
bash deploy/manage.sh deploy
```

这会创建 MySQL、应用和 Nginx 容器。失败时诊断状态后重试，已有 MySQL 数据卷继续保留。通用 Compose 默认在 `9818` 提供 HTTP，应用与 MySQL 使用内部网络。首次启动若没有配置管理员密码，可在服务器本机读取 `data/admin_password.txt`。

## 磁盘与构建缓存

- 仍用原来的两步更新，不需要定时任务。首次运行会创建独立的 `docker-container` 构建器并拉取 `moby/buildkit:buildx-stable-1`，需要本机 Docker 可创建 BuildKit 容器并访问镜像仓库。请使用相同发布账号、Docker 配置和部署目录。专用构建器名称写在 `.hgt-deploy/builder`，缺失对应实例或驱动不符会停止，禁止改填共享实例。旧构建器里的历史缓存保持原样。
- [BuildKit 回收策略](https://docs.docker.com/build/cache/garbage-collection/) 和发布结束后的 [Buildx 回收](https://docs.docker.com/reference/cli/docker/buildx/prune/) 都以 5 GB 为目标。构建中的占用峰值、不可回收层、镜像及数据库不受此额度约束。默认要求部署目录和 Docker 数据目录所在分区各有 2048 MiB 可用，`HGT_MIN_FREE_MB` 可调整。空间不足会尽量回收专用缓存，再检查已过期的项目镜像，仍不足就停止构建。首次运行没有专用缓存，只检查过期镜像。
- 成功切换后保留当前和最近两个不同版本。筛选本目录备份对应的回滚标签，提交标签须额外匹配镜像 ID 和提交标记。容器仍引用或归属不明的镜像跳过。清理不删除数据库卷、SQL 备份、其他项目资源或未经确认的旧标签。退役版本的 SQL 文件仍在，镜像不会随备份永久保留。回到更旧的提交需要重新构建。
- 只读查看缓存占用可在部署目录执行 `./dc buildx du --builder "$(cat .hgt-deploy/builder)"`，标准安装用 `docker` 替换 `./dc`。专用缓存存放在 BuildKit 卷内，`system df` 的 Build Cache 一栏无法单独反映它。脚本不会调用全局 prune。

## 验收与回滚

```bash
bash deploy/manage.sh status
```

`status` 只读输出容器、实际运行镜像和健康接口。更新成功前还会核对应用镜像、根路径与 /preview/ 的入口和构建资源摘要和 MySQL 容器 ID，并打印回滚编号。

```bash
bash deploy/manage.sh rollback
```

回滚也是应用变更，按流程审批后执行。无参数时按记录自动选择上一个可用的不同版本，跳过丢失镜像，旧部署按备份时间补齐记录。连续回滚可退到第二个版本，原版本的安全快照保留为后续候选。每次先看 `status`，没有可用备份就停止。仍可显式指定有效的 `backup.*` 编号。回滚前也会备份当前镜像和 MySQL，使用当前部署配置恢复指定应用镜像。应用数据仍保留在数据库内；如果旧版本和现在的数据库结构不兼容，数据库恢复需要单独评估和审批。

## 清理旧发布入口

```bash
bash deploy/manage.sh cleanup
```

先确认显示的文件确实是旧 `wawanode-release.sh`。验证新入口后，可执行 `bash deploy/manage.sh cleanup --apply` 将该文件移入 `.hgt-deploy/legacy.*`。回退时可从归档移回原处。这条归档命令会保留历史备份、镜像、`dc`、TLS 续期脚本及配置保留。
