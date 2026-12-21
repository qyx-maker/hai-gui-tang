#!/usr/bin/env bash
# Exercise the real deploy entrypoint against a disposable repo + fake Docker.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HGT_DEPLOY_DIR="$tmp/run" HGT_HEALTH_URL=http://127.0.0.1:9818
export PATH="$tmp/bin:$PATH" LC_ALL=C
mkdir -p "$tmp/bin" "$tmp/src/deploy" "$tmp/run/images"
cp "$root"/deploy/{manage.sh,storage.sh,buildkitd.toml} "$tmp/src/deploy"
cd "$tmp/src"
git init -q
git config user.name tester
git config user.email tester@example.invalid
git add deploy
version() {
    git commit -qm "$1" --allow-empty
    git rev-parse HEAD
}
run() { bash deploy/manage.sh "$@"; }
fail() { if run "$@"; then echo "unexpected success: $*" >&2; exit 1; fi; }
r=$tmp/run
s=$r/.hgt-deploy
touch "$r/compose.yaml"
for cmd in flock ss; do printf '#!/bin/sh\nexit 0\n' > "$tmp/bin/$cmd"; done
cat > "$tmp/bin/df" <<'DF'
#!/bin/sh
echo "/disk 9999999 0 ${FREE:-9000000} 0% /"
DF
cat > "$tmp/bin/curl" <<'CURL'
#!/usr/bin/env bash
case "${!#}" in
    */healthz) [[ $(cat current) != "${BAD:-}" ]] || exit 1; echo '{"ok":true}' ;;
    *) printf '/preview/assets/test.js' ;;
esac
CURL
if ! command -v sha256sum >/dev/null; then
    printf '#!/bin/sh\nexec shasum -a 256 "$@"\n' > "$tmp/bin/sha256sum"
fi
cat > "$r/dc" <<'DC'
#!/usr/bin/env bash
set -eu
echo "$*" >> calls
case "$1 $2" in
    "info "*) pwd ;;
    "buildx create") echo "$4" > owned ;;
    "buildx inspect") [[ $3 == "$(cat owned)" ]]; echo 'Driver: docker-container'; echo 'Status: running' ;;
    "buildx prune"|"buildx build")
        if [[ $3 == --help ]]; then echo --max-used-space; exit 0; fi
        [[ $3 == --builder && $4 == "$(cat owned)" ]] || { touch unsafe; exit 1; }
        if [[ $2 == build ]]; then
            [[ " $* " == *" --load "* ]]
            while [[ $1 != -t ]]; do shift; done
            echo "${2#*:}" > "images/$2"
        fi ;;
    "image inspect")
        ref=${!#}
        if [[ -f images/$ref ]]; then cat "images/$ref"; else exit 1; fi ;;
    "image rm") [[ $3 == --no-prune && $4 == haiguitang:* ]]; rm "images/$4" ;;
    "inspect "*) cat current ;;
    "ps -aq") if [[ ${4#*=} == "${USED:-}" ]]; then echo other; fi ;;
    "run "*) [[ -z ${FAIL_IMPORT:-} ]] ;;
    "tag "*) echo "$2" > "images/$3" ;;
    "compose "*)
        shift
        file=
        while [[ $1 == -f ]]; do file=$2; shift 2; done
        case "$1" in
            config) if [[ $2 == --services ]]; then echo app; fi ;;
            ps) if [[ ${!#} == db ]]; then echo db; elif [[ -f current ]]; then echo app; fi ;;
            up) if [[ ${!#} == app ]]; then
                tag=$(awk -F"'" '/image:/ {print $2}' "$file")
                cat "images/$tag" > current
            fi ;;
            exec) case $3 in
                db) echo 'CREATE TABLE test' ;;
                app) if [[ $4 == test ]]; then [[ $6 != /app/web/app.js ]]; else printf '/preview/assets/test.js' | sha256sum; fi ;;
            esac ;;
            *) exit 1 ;;
        esac ;;
    *) touch unsafe; exit 1 ;;
esac
DC
chmod +x "$tmp/bin/"* "$r/dc"
a=$(version a)
run deploy
fail rollback
run status
b=$(version b)
run update
c=$(version c)
run update
# Emulate a legacy manifest with only one rollback pointer.
sed '/^# reserve:/d' "$s/app.compose.yaml" > "$r/temp"
mv "$r/temp" "$s/app.compose.yaml"
echo "$a" > "$r/images/another:app"
echo keep > "$r/images/haiguitang:unrelated"
d=$(version d)
run update
[[ $(cat "$r/current") == "$d" && ! -e "$r/images/haiguitang:$a" ]]
grep -q 'buildx build --builder .* --load .*--allow network.host' "$r/calls"
[[ $(ls "$r/images"/haiguitang:rollback-* | wc -l) -eq 2 ]]
[[ $(find "$s" -name db.sql.gz | wc -l) -eq 3 ]]
run rollback
[[ $(cat "$r/current") == "$c" ]]
run rollback
[[ $(cat "$r/current") == "$b" ]]
# Re-deploy a previously retained SHA. Keep two distinct predecessors.
run update
[[ $(cat "$r/current") == "$d" ]]
run rollback
[[ $(cat "$r/current") == "$b" ]]
e=$(version e)
FREE=100 fail update
grep -q 'max-used-space 1$' "$r/calls"
[[ ! -e "$r/images/haiguitang:$e" ]]
FAIL_IMPORT=1 fail update
[[ ! -e "$r/images/haiguitang:$e" ]]
BAD=$e fail update
[[ $(cat "$r/current") == "$b" && ! -e "$r/images/haiguitang:$e" ]]
USED=$d run update
[[ -e "$r/images/haiguitang:$d" ]]
remove=$(sed -n 's/^# rollback: backup\.//p' "$s/app.compose.yaml")
rm "$r/images/haiguitang:rollback-$remove"
run rollback
[[ $(cat "$r/current") == "$c" ]]
echo default > "$s/builder"
fail update
[[ $(cat "$r/images/another:app") == "$a" && -f "$r/images/haiguitang:unrelated" && ! -f $r/unsafe ]]
grep -q 'max-used-space 5000000000$' "$r/calls"
if grep -Eq '^(builder prune|system prune|volume |image prune|buildx use)' "$r/calls"; then exit 1; fi
echo 'PASS: deploy, upgrade, retention, disk, import, automatic recovery, rollback queue, isolation'
