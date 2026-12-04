#!/usr/bin/env bash
set -Eeuo pipefail
export LC_ALL=C
umask 077

usage() {
    cat <<'HELP'
用法：bash wawanode-release.sh [完整提交 SHA] [--allow-active]
默认从 GitHub 获取 main 的最新提交。指定 SHA 时，必须能从 main 追溯。
--allow-active 允许在房间尚有连接时切换，进行中的对局可能丢失。
HELP
}

die() { printf '%s\n' "$*" >&2; exit 1; }

target=
allow_active=0
for arg in "$@"; do
    case "$arg" in
        -h|--help) usage; exit 0 ;;
        --allow-active) allow_active=1 ;;
        *) [[ -z "$target" && "$arg" =~ ^[0-9a-f]{40}$ ]] || die "参数应为完整提交 SHA 或 --allow-active"
           target=$arg ;;
    esac
done

cd "${HGT_DEPLOY_DIR:-/opt/haiguitang-docker}"
[[ -x ./dc && -f compose.yaml && -r tls/cert.pem ]] || die "当前目录缺少 WawaNode 的 dc、compose.yaml 或 TLS 证书"
mkdir -p releases
exec 9>releases/.deploy.lock
flock -n 9 || die "已有发布在运行"

repo=https://github.com/qyx-maker/hai-gui-tang.git
ip=45.205.18.78
port=9818
current=$(awk '$1 == "image:" && $2 ~ /^haiguitang-wawa:/ {print $2}' compose.yaml)
[[ "$current" =~ ^haiguitang-wawa:[[:alnum:]_.-]+$ ]] || die "无法识别 Compose 中的应用镜像"
app=$(./dc compose ps -q app)
db=$(./dc compose ps -q db)
[[ -n "$app" && -n "$db" ]] || die "应用和 MySQL 应处于运行状态"
running_image=$(./dc inspect --format '{{.Image}}' "$app")
[[ "$running_image" == "$(./dc image inspect --format '{{.Id}}' "$current")" ]] ||
    die "应用容器的镜像与 Compose 配置不一致"

https_get() {
    curl --noproxy '*' --fail --silent --show-error --connect-timeout 4 --max-time 12 \
        --cacert tls/cert.pem --resolve "$ip:$port:127.0.0.1" "https://$ip:$port$1"
}

verify_health() {
    https_get /healthz | grep -Eq '"ok"[[:space:]]*:[[:space:]]*true'
}

verify_health
release_dir=$(mktemp -d "$PWD/releases/github.XXXXXX")
source_dir="$release_dir/source"
clone_options=(--branch main --single-branch --no-checkout)
if [[ -z "$target" ]]; then clone_options+=(--depth 1); fi
(
    umask 022
    git clone "${clone_options[@]}" "$repo" "$source_dir"
    cd "$source_dir"
    sha=${target:-$(git rev-parse origin/main)}
    git merge-base --is-ancestor "$sha" origin/main || die "该提交不能从 GitHub main 追溯"
    git checkout --quiet --detach "$sha"
    [[ "$(git rev-parse HEAD)" == "$sha" && -z "$(git status --porcelain)" ]] ||
        die "检出的提交或工作区状态不正确"
)
sha=$(cd "$source_dir" && git rev-parse HEAD)
next="haiguitang-wawa:$sha"
if [[ "$current" == "$next" ]]; then
    printf '当前已运行 %s，健康检查通过。\n' "$sha"
    exit 0
fi

printf '构建 GitHub 提交 %s\n' "$sha"
./dc build --network host --label "org.opencontainers.image.revision=$sha" -t "$next" "$source_dir"
[[ "$(./dc image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$next")" == "$sha" ]]
./dc run --rm --network none --read-only \
    --user "$(id -u haiguitang-trial):$(id -g haiguitang-trial)" \
    -e HAIGUITANG_DATABASE_URL=sqlite:////tmp/hgt-release-probe.db "$next" \
    python -c 'from server.app import app; print(app.title)'

backup=$(mktemp -d "$PWD/releases/rollback-${current#*:}.XXXXXX")
rollback_tag="haiguitang-wawa:rollback-${current#*:}"
./dc tag "$running_image" "$rollback_tag"
cp -p compose.yaml "$backup/compose.yaml"
./dc compose exec -T db sh -c 'export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"; exec mysqldump -u root --single-transaction --quick --no-tablespaces --set-gtid-purged=OFF "$MYSQL_DATABASE"' </dev/null \
    | gzip -1 > "$backup/db.sql.gz"
gzip -t "$backup/db.sql.gz"
gzip -dc "$backup/db.sql.gz" | awk '/^CREATE TABLE/ { tables++ } END { if (tables < 1) exit 1 }'
printf '备份和旧配置：%s\n回滚镜像：%s\n' "$backup" "$rollback_tag"

if (( ! allow_active )); then
    connections=$(ss -tn state established "( sport = :$port )" | awk 'NR>1 {n++} END{print n+0}')
    health=$(https_get /healthz)
    if (( connections > 0 )) && ! grep -Eq '"rooms"[[:space:]]*:[[:space:]]*0([,}])' <<< "$health"; then
        die "检测到房间和连接，已保留备份并跳过切换。请等玩家离房后重跑。"
    fi
fi

restore_on_error() {
    local result=$?
    if (( result == 0 )); then return; fi
    printf '发布失败，正在尝试恢复上一版 %s\n' "$current" >&2
    if cp -p "$backup/compose.yaml" compose.yaml &&
       ./dc compose up -d --no-deps --wait --wait-timeout 75 app && verify_health; then
        printf '上一版应用已恢复，数据库备份保存在 %s\n' "$backup" >&2
    else
        printf '自动恢复未通过检查，请用 %s/compose.yaml 和回滚镜像检查。\n' "$backup" >&2
    fi
}
trap restore_on_error EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
updated=$(mktemp "$PWD/.compose-release.XXXXXX")
cp -p compose.yaml "$updated"
awk -v image="$next" '
    $1 == "image:" && $2 ~ /^haiguitang-wawa:/ {
        sub(/haiguitang-wawa:[^[:space:]]+/, image)
        lines++
    }
    { print }
    END { if (lines != 1) exit 1 }
' compose.yaml > "$updated"
mv -f "$updated" compose.yaml
./dc compose config --quiet
./dc compose up -d --no-deps --wait --wait-timeout 75 app
[[ "$(./dc inspect --format '{{.Image}}' "$(./dc compose ps -q app)")" == "$(./dc image inspect --format '{{.Id}}' "$next")" ]]
[[ "$(./dc compose ps -q db)" == "$db" ]]
verify_health
for name in app.js style.css; do
    hash=$(sha256sum "$source_dir/web/$name" | awk '{print $1}')
    https_get "/static/$name?v=${hash:0:16}" | sha256sum | awk -v hash="$hash" '$1 == hash {ok=1} END {exit !ok}'
done
preview=$(https_get /preview/)
preview_hash=$(./dc compose exec -T app sha256sum /app/frontend/dist/index.html | awk '{print $1}')
https_get /preview/ | sha256sum | awk -v hash="$preview_hash" '$1 == hash {ok=1} END {exit !ok}'
assets=$(printf '%s\n' "$preview" | grep -Eo '/preview/assets/[[:alnum:]_.-]+')
while IFS= read -r asset; do
    hash=$(./dc compose exec -T app sha256sum "/app/frontend/dist/assets/${asset##*/}" | awk '{print $1}')
    https_get "$asset" | sha256sum | awk -v hash="$hash" '$1 == hash {ok=1} END {exit !ok}'
done <<< "$assets"
./dc compose ps
trap - EXIT INT TERM
printf '已发布：%s\n源码：%s\n回滚配置：%s/compose.yaml\n' "$sha" "$source_dir" "$backup"
