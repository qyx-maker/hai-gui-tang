# Sourced by manage.sh under the deployment lock. Never prune a shared builder.
builder=
cache_limit=5000000000
min_free_mb=${HGT_MIN_FREE_MB:-2048}

cache_gc() {
    [[ $builder ]] || return 0
    local target=${1:-$cache_limit}
    # Do not trigger another bootstrap/pull from the exit trap after a failed boot.
    if [[ ${2:-0} != 0 ]]; then
        "${docker_cmd[@]}" buildx inspect "$builder" | grep -E '^Status:[[:space:]]+running' >/dev/null || return 1
    fi
    "${docker_cmd[@]}" buildx prune --builder "$builder" --force --all --max-used-space "$target"
}

disk_ok() {
    local path free
    for path in "$runtime" "$docker_root"; do
        free=$(df -Pk "$path" | awk 'END { print $4 }') || return 1
        [[ $free =~ ^[0-9]+$ ]] && (( free >= min_free_mb * 1024 )) || return 1
    done
}

prepare_builder() {
    local name driver help
    local opts=(--driver docker-container)
    [[ $min_free_mb =~ ^[1-9][0-9]{0,6}$ ]] || die "HGT_MIN_FREE_MB 必须是正整数"
    docker_root=$("${docker_cmd[@]}" info --format '{{.DockerRootDir}}')
    [[ -d $docker_root ]] || die "无法检查 Docker 数据目录，请确认使用本机 Docker"
    help=$("${docker_cmd[@]}" buildx prune --help)
    [[ $help == *--max-used-space* ]] || die "需要支持 --max-used-space 的 Docker Buildx 插件"
    if [[ -f $state/builder ]]; then
        name=$(cat "$state/builder")
        [[ $name =~ ^hgt-[0-9a-f]{24}$ ]] || die "专用构建器记录损坏，停止清理"
    else
        if ! disk_ok && [[ $action == update && $current_id ]]; then
            retire_images "$current_id" || die "无法安全识别受保护版本"
        fi
        disk_ok || die "首次构建空间不足，未触碰共享缓存。请检查部署目录及 Docker 分区"
        name=hgt-$(od -An -N12 -tx1 /dev/urandom | tr -d ' \n')
        if "$use_host_network"; then
            opts+=(--driver-opt network=host --buildkitd-flags=--allow-insecure-entitlement=network.host)
        fi
        "${docker_cmd[@]}" buildx create --name "$name" \
            --buildkitd-config "$repo/deploy/buildkitd.toml" "${opts[@]}" >/dev/null
        printf '%s\n' "$name" > "$scratch/builder"
        mv "$scratch/builder" "$state/builder"
    fi
    driver=$("${docker_cmd[@]}" buildx inspect "$name" | awk '$1=="Driver:" { print $2 }')
    [[ $driver == docker-container ]] || die "专用构建器不可用，拒绝清理默认构建器"
    builder=$name
    if ! disk_ok; then
        printf '剩余空间不足，仅回收 %s 的可释放缓存。\n' "$builder"
        cache_gc 1
        if ! disk_ok && [[ $action == update && $current_id ]]; then
            retire_images "$current_id" || die "无法安全识别受保护版本"
        fi
        disk_ok || die "空间不足或无法读取分区，构建前至少需要 ${min_free_mb} MiB"
    fi
}

image_id() { "${docker_cmd[@]}" image inspect --format '{{.Id}}' "$1"; }

# Only trust exact pairs created by checkpoint(), including pre-upgrade pairs.
valid_backup() {
    local key=$1 tag
    [[ $key =~ ^backup\.[a-zA-Z0-9]+$ && ! -L $state/$key && -f $state/$key/image ]] || return 1
    tag="haiguitang:rollback-${key#backup.}"
    [[ $(cat "$state/$key/image") == "$tag" ]] || return 1
    render_override "$tag" | cmp -s "$state/$key/app.compose.yaml" -
}

# Keep a queue of distinct image IDs. Prefer the committed order over mtimes.
first=
second=
first_id=
second_id=
remember() {
    local key=$1 id
    valid_backup "$key" && [[ -s $state/$key/db.sql.gz ]] || return 0
    id=$(image_id "haiguitang:rollback-${key#backup.}" 2>/dev/null) || return 0
    [[ $id && $id != "$current_id" && $id != "$first_id" && $id != "$second_id" ]] || return 0
    if [[ ! $first ]]; then
        first=$key; first_id=$id
    elif [[ ! $second ]]; then
        second=$key; second_id=$id
    fi
}

read_history() {
    local key
    current_id=$("${docker_cmd[@]}" inspect --format '{{.Image}}' "$app")
    [[ $current_id ]] || die "无法识别当前镜像"
    if [[ -f $active ]]; then
        while read -r key; do remember "$key"; done < <(sed -nE 's/^# (rollback|reserve): (backup\.[a-zA-Z0-9]+)$/\2/p' "$active")
    fi
    # Migrate older releases, or skip a missing tag. Ignore unfinished new checkpoints.
    if [[ ! $second ]]; then
        while read -r key; do
            [[ -f $state/$key/pending ]] && continue
            remember "$key"
            [[ ! $second ]] || break
        done < <(find "$state" -maxdepth 1 -type d -name 'backup.*' -exec ls -dt {} + | sed 's|.*/||')
    fi
}

write_history() {
    local previous=${backup##*/} older=$first target
    target=$(image_id "$next")
    if [[ $target == "$first_id" ]]; then older=$second; fi
    if [[ $action == rollback ]]; then
        # Continue backwards before offering the safety snapshot as a way back.
        if [[ $older ]]; then
            previous=$older
            older=${backup##*/}
        fi
    fi
    first=$previous
    second=$older
    printf '# rollback: %s\n' "$first" >> "$candidate"
    if [[ $second ]]; then printf '# reserve: %s\n' "$second" >> "$candidate"; fi
}

remove_tag() {
    local ref=$1 id=$2
    [[ $(image_id "$ref" 2>/dev/null) == "$id" ]] || return 0
    "${docker_cmd[@]}" image rm --no-prune "$ref" || printf '镜像标签暂留：%s\n' "$ref" >&2
}

retire_images() {
    local live a= b= dir key tag id rev used
    live=${1:-}
    if [[ ! $live ]]; then live=$(image_id "$next") || return 1; fi
    if [[ $first ]]; then a=$(image_id "haiguitang:rollback-${first#backup.}") || return 1; fi
    if [[ $second ]]; then b=$(image_id "haiguitang:rollback-${second#backup.}") || return 1; fi
    [[ $live ]] || return 1
    for dir in "$state"/backup.*; do
        key=${dir##*/}
        [[ $key != "$first" && $key != "$second" ]] || continue
        valid_backup "$key" || continue
        tag="haiguitang:rollback-${key#backup.}"
        [[ $tag != "$next" ]] || continue
        id=$(image_id "$tag" 2>/dev/null) || continue
        [[ $id && $id != "$live" ]] || continue
        used=$("${docker_cmd[@]}" ps -aq --filter "ancestor=$id") || return 1
        [[ ! $used ]] || continue
        # Remove the SHA alias only if the same backup and OCI revision prove ownership.
        if [[ $id != "$a" && $id != "$b" ]]; then
            rev=$("${docker_cmd[@]}" image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$tag") || continue
            if [[ $rev =~ ^[0-9a-f]{40}$ ]]; then remove_tag "haiguitang:$rev" "$id"; fi
        fi
        remove_tag "$tag" "$id"
    done
}
