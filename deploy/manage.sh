#!/usr/bin/env bash
set -Eeuo pipefail
export LC_ALL=C
umask 077

usage() {
    cat <<'HELP'
用法：bash deploy/manage.sh <deploy|update|rollback|status|cleanup> [选项]
deploy / update [--sha <完整提交 SHA>]
rollback [备份编号]  默认自动选择上一个可用版本
status
cleanup [--apply]

deploy 首次启动，update 更新应用，rollback 恢复应用镜像，status 只读查询。
cleanup 默认只列出可归档的旧脚本，--apply 才执行归档。
脚本从当前检出的提交构建。请先手动 git pull --ff-only。
HELP
}

die() { printf '%s\n' "$*" >&2; exit 1; }

action=${1:---help}
case "$action" in
    -h|--help) usage; exit 0 ;;
    deploy|update|rollback|status|cleanup) shift ;;
    *) usage >&2; exit 2 ;;
esac

expected=
requested=
apply_cleanup=false
case "$action" in
    deploy|update)
        if (( $# )); then
            [[ $# == 2 && $1 == --sha && $2 =~ ^[a-f0-9]{40}$ ]] || die "请传入 --sha 与完整提交 SHA"
            expected=$2
        fi ;;
    rollback)
        [[ $# -le 1 ]] || die "只能指定一个备份编号"
        requested=${1:-}
        [[ ! $requested || $requested =~ ^backup\.[a-zA-Z0-9]+$ ]] || die "备份编号格式无效" ;;
    cleanup)
        if (( $# )); then
            [[ $# == 1 && $1 == --apply ]] || die "cleanup 只接受 --apply"
            apply_cleanup=true
        fi ;;
    status) [[ $# == 0 ]] || die "status 不接受参数" ;;
esac

repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
runtime=${HGT_DEPLOY_DIR:-}
wawa=/opt/haiguitang-docker
if [[ ! $runtime && -f $wawa/compose.yaml && -x $wawa/dc ]]; then
    runtime=$wawa
fi
runtime=$(cd -- "${runtime:-$repo}" && pwd -P)
cd -- "$runtime"

state="$runtime/.hgt-deploy"
active="$state/app.compose.yaml"
if [[ -f compose.yaml && -x ./dc ]]; then
    docker_cmd=("$runtime/dc")
    base="$runtime/compose.yaml"
    health_url=${HGT_HEALTH_URL:-https://45.205.18.78:9818}
    use_host_network=true
else
    docker_cmd=(docker)
    base="$runtime/docker-compose.yml"
    health_url=${HGT_HEALTH_URL:-http://127.0.0.1:9818}
    use_host_network=false
fi

[[ -r $base ]] || die "部署目录缺少 Compose 配置：$base"
[[ $health_url =~ ^(https?)://([a-zA-Z0-9._-]+)(:([0-9]+))?/?$ ]] || die "健康检查地址格式无效"
scheme=${BASH_REMATCH[1]}
host=${BASH_REMATCH[2]}
port=${BASH_REMATCH[4]:-}
health_url=${health_url%/}
if [[ ! $port ]]; then
    port=80
    [[ $scheme != https ]] || port=443
fi
curl_args=(--noproxy '*' -fsS --connect-timeout 4 --max-time 12 --resolve "$host:$port:127.0.0.1")
if [[ $scheme == https ]]; then
    cert=${HGT_TLS_CERT:-$runtime/tls/cert.pem}
    [[ -r $cert ]] || die "找不到健康检查使用的 TLS 证书：$cert"
    curl_args+=(--cacert "$cert")
fi

compose_at() {
    local extra=$1
    shift
    local args=(-f "$base")
    [[ ! -f $extra ]] || args+=(-f "$extra")
    "${docker_cmd[@]}" compose "${args[@]}" "$@"
}

compose_live() { compose_at "$active" "$@"; }
repo_git() { (cd -- "$repo" && git "$@"); }
http_get() { curl "${curl_args[@]}" "$health_url$1"; }

if [[ $action == status ]]; then
    compose_live ps
    app=$(compose_live ps -q app)
    if [[ $app ]]; then
        "${docker_cmd[@]}" inspect --format '运行镜像：{{.Config.Image}}' "$app"
        http_get /healthz
        printf '\n'
    fi
    if [[ -f $active ]]; then
        sed -nE 's/^# (rollback|reserve): /可回滚候选：/p' "$active"
    fi
    if [[ -f $state/builder ]]; then
        printf '专用构建器：%s（缓存回收目标 5GB）\n' "$(cat "$state/builder")"
    fi
    exit 0
fi

lock_deploy() {
    command -v flock >/dev/null || die "需要 flock（Rocky Linux 的 util-linux）"
    mkdir -p -- "$state"
    exec 9>"$state/lock"
    flock -n 9 || die "已有部署操作在运行"
}

if [[ $action == cleanup ]]; then
    # 只归档已确认废弃的旧发布入口。保留部署配置、TLS、Docker 包装器和历史备份。
    legacy="$runtime/wawanode-release.sh"
    if [[ ! -f $legacy || -L $legacy ]]; then
        printf '没有可归档的旧发布脚本。\n'
        exit 0
    fi
    if ! "$apply_cleanup"; then
        printf '可归档：%s\n' "$legacy"
        exit 0
    fi
    lock_deploy
    archive=$(mktemp -d "$state/legacy.XXXXXXXX")
    mv -- "$legacy" "$archive/"
    printf '已归档：%s/wawanode-release.sh\n' "$archive"
    exit 0
fi

command -v ss >/dev/null || die "需要 ss（Rocky Linux 的 iproute）检查在线连接"
lock_deploy
compose_live config --quiet
source "$repo/deploy/storage.sh"

assert_idle() {
    local established health
    established=$(ss -Htn state established "( sport = :$port )")
    [[ $established ]] || return 0
    health=$(http_get /healthz) || die "有在线连接，且无法确认对局状态；已停止切换"
    if ! grep -Eq '"rooms"[[:space:]]*:[[:space:]]*0([,}])' <<< "$health"; then
        die "检测到在线连接及房间，请等玩家离房后重跑"
    fi
}

render_override() {
    local image=$1
    printf "services:\n  app:\n    image: '%s'\n" "$image"
}

write_override() { render_override "$2" > "$1"; }

verify_asset() {
    local file=$1 endpoint=$2 override=$3 expected_hash actual_hash
    expected_hash=$(compose_at "$override" exec -T app sha256sum "$file") || return
    actual_hash=$(http_get "$endpoint" | sha256sum) || return
    [[ ${expected_hash%% *} == "${actual_hash%% *}" ]] || {
        printf '资源摘要不匹配：%s\n' "$endpoint" >&2
        return 1
    }
}

verify_live() {
    local image=$1 override=$2 require_preview=$3 app_id running image_id health page assets asset name
    app_id=$(compose_at "$override" ps -q app) || return
    running=$("${docker_cmd[@]}" inspect --format '{{.Image}}' "$app_id") || return
    image_id=$("${docker_cmd[@]}" image inspect --format '{{.Id}}' "$image") || return
    [[ $running == "$image_id" ]] || return 1
    health=$(http_get /healthz) || return
    grep -Eq '"ok"[[:space:]]*:[[:space:]]*true' <<< "$health" || return
    # A rollback may still point to a pre-migration image.
    if [[ $require_preview == no ]] && compose_at "$override" exec -T app test -f /app/web/app.js; then
        for name in app.js style.css; do
            verify_asset "/app/web/$name" "/static/$name" "$override" || return
        done
    else
        verify_asset /app/frontend/dist/index.html / "$override" || return
    fi
    if [[ $require_preview == yes ]] ||
        compose_at "$override" exec -T app test -f /app/frontend/dist/index.html; then
        verify_asset /app/frontend/dist/index.html /preview/ "$override" || return
        page=$(http_get /preview/) || return
        assets=$(grep -Eo '/preview/assets/[[:alnum:]_.-]+' <<< "$page") || return
        while IFS= read -r asset; do
            verify_asset "/app/frontend/dist/assets/${asset##*/}" "$asset" "$override" || return
        done <<< "$assets"
    fi
}

build_image() {
    local context="$scratch/source"
    local args=(--label "org.opencontainers.image.revision=$sha" -t "$next")
    if "$use_host_network"; then
        args=(--network host --allow network.host "${args[@]}")
    fi
    mkdir -p -- "$context"
    # 从提交对象导出，不把本机 .env、数据卷或未跟踪的文件带进镜像。
    repo_git archive "$sha" | (umask 022; tar -xf - -C "$context")
    if ! image_id "$next" >/dev/null 2>&1; then
        fresh_tag=true
        "${docker_cmd[@]}" buildx build --builder "$builder" --load "${args[@]}" "$context"
    fi
    [[ $("${docker_cmd[@]}" image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$next") == "$sha" ]]
    # 导入检查不用启动数据库。显式内存 DSN 避免 SQLite 默认路径在只读镜像中建目录。
    "${docker_cmd[@]}" run --rm --network none --read-only -e HAIGUITANG_DATABASE_URL=sqlite:///:memory: "$next" \
        python -c 'from server.app import app; print(app.title)'
}

checkpoint() {
    local app_id=$1 image_id
    backup=$(mktemp -d "$state/backup.XXXXXXXX")
    image_id=$("${docker_cmd[@]}" inspect --format '{{.Image}}' "$app_id")
    touch "$backup/pending"
    old_image="haiguitang:rollback-${backup##*.}"
    "${docker_cmd[@]}" tag "$image_id" "$old_image"
    write_override "$backup/app.compose.yaml" "$old_image"
    printf '%s\n' "$old_image" > "$backup/image"
    cp -p -- "$base" "$backup/base.compose.yaml"
    compose_live exec -T db sh -ec \
        'export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"; exec mysqldump -u root --single-transaction --quick --no-tablespaces --set-gtid-purged=OFF "$MYSQL_DATABASE"' \
        </dev/null | gzip -1 > "$backup/db.sql.gz"
    gzip -t "$backup/db.sql.gz"
    gzip -dc "$backup/db.sql.gz" | awk '/^CREATE TABLE/ { found=1 } END { exit !found }'
    printf '已备份 MySQL 和应用镜像：%s\n' "$backup"
}

apply_app() {
    local override=$1 services proxy
    compose_at "$override" up -d --no-build --no-deps --wait --wait-timeout 90 app || return
    services=$(compose_at "$override" config --services) || return
    if grep -qx nginx <<< "$services"; then
        proxy=$(compose_at "$override" ps -q nginx) || return
        if [[ $proxy ]]; then
            compose_at "$override" exec -T nginx nginx -s reload || return
        fi
    fi
}

on_exit() {
    local result=$?
    trap - EXIT
    set +e
    if (( result != 0 )) && [[ $switching == true && $backup ]]; then
        printf '验收失败，正在恢复切换前的应用。\n' >&2
        if apply_app "$backup/app.compose.yaml" && verify_live "$old_image" "$backup/app.compose.yaml" no; then
            switching=false
            printf '已恢复切换前的应用，备份位于 %s\n' "$backup" >&2
        else
            printf '自动恢复未通过，保留镜像及备份：%s\n' "$backup" >&2
        fi
    fi
    if (( result != 0 )) && [[ $fresh_tag == true && $switching == false && $committed == false ]]; then
        failed_id=$(image_id "$next" 2>/dev/null)
        if [[ $failed_id ]] && used=$("${docker_cmd[@]}" ps -aq --filter "ancestor=$failed_id") && [[ ! $used ]]; then
            remove_tag "$next" "$failed_id"
        fi
    fi
    if [[ $builder ]] && ! cache_gc "$cache_limit" "$result"; then
        printf '专用缓存回收失败，请检查构建器 %s。\n' "$builder" >&2
    fi
    rm -rf -- "$scratch"
    exit "$result"
}

scratch=$(mktemp -d "$state/staging.XXXXXXXX")
candidate="$scratch/app.compose.yaml"
backup=
old_image=
switching=false
fresh_tag=false
committed=false
trap on_exit EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

app=$(compose_live ps -q app)
db=$(compose_live ps -q db)
if [[ $action == rollback ]]; then
    [[ $db ]] || die "MySQL 未运行，无法安全回滚应用"
    app=$(compose_live ps -aq app)
    [[ $app ]] || die "未找到当前应用容器"
    read_history
    requested=${requested:-$first}
    [[ $requested ]] && valid_backup "$requested" || die "找不到可回滚的备份"
    printf '选中回滚备份：%s\n' "$requested"
    next=$(cat "$state/$requested/image")
    [[ $next =~ ^haiguitang:rollback-[a-zA-Z0-9]+$ ]] || die "备份中的镜像标签无效"
    "${docker_cmd[@]}" image inspect "$next" >/dev/null
    if verify_live "$next" "$active" no; then
        printf '已运行该备份版本：%s\n' "$requested"
        exit 0
    fi
    preview=no
else
    changes=$(repo_git status --porcelain --untracked-files=all) || die "无法读取源码目录的 Git 状态"
    [[ ! $changes ]] || die "源码目录有未提交改动，请使用干净检出"
    sha=$(repo_git rev-parse --verify HEAD) || die "无法解析要部署的提交"
    [[ ! $expected || $sha == "$expected" ]] || die "服务器的 HEAD 与确认的提交不一致"
    next="haiguitang:$sha"
    preview=yes
    if [[ $action == update ]]; then
        [[ $app && $db ]] || die "更新要求应用和 MySQL 正在运行"
        read_history
        if verify_live "$next" "$active" yes 2>/dev/null; then
            printf '已经运行并校验：%s\n' "$sha"
            exit 0
        fi
    elif [[ $app ]]; then
        die "应用已运行，请使用 update"
    fi
    assert_idle
    prepare_builder
    build_image
fi

write_override "$candidate" "$next"
compose_at "$candidate" config --quiet
if [[ $action == deploy ]]; then
    compose_live up -d --no-recreate --wait --wait-timeout 180 db
    db=$(compose_live ps -q db)
    apply_app "$candidate"
    services=$(compose_live config --services)
    if grep -qx nginx <<< "$services"; then
        compose_at "$candidate" up -d --no-deps --no-recreate --wait --wait-timeout 90 nginx
    fi
else
    assert_idle
    checkpoint "$app"
    write_history
    assert_idle
    switching=true
    apply_app "$candidate"
fi

[[ $db && $(compose_live ps -q db) == "$db" ]] || die "MySQL 容器发生变化"
verify_live "$next" "$candidate" "$preview" || die "应用或网页资源验收失败"
mv -- "$candidate" "$active"
switching=false
committed=true
if [[ $backup ]]; then
    rm -f -- "$backup/pending"
    retire_images || printf '旧镜像未完全清理，保留待下次重试。\n' >&2
fi
compose_live ps
printf '已完成 %s，运行镜像：%s\n' "$action" "$next"
if [[ $action == update ]]; then
    printf '回滚编号：%s\n' "${backup##*/}"
fi
