#!/bin/bash
# Use the verified private observer as a control or build a separate observer.
set -euo pipefail
umask 077
root=/home/helena/dev/helworks-emu
old=/mnt/media_4tb_1/helworks-runs/x360-pause
out=/mnt/media_8tb_2/helworks-runs/x360-harness
image=sha256:43031fd895a2fbd55371dcf9153e888607d00feb66db6a40e74a045b7090e480
mountpoint -q /mnt/media_4tb_1
mountpoint -q /mnt/media_8tb_2
tools=$(realpath -e "$(dirname "$0")")
[[ "$tools" == "$out"/tools-* && "$(realpath -e "$out")" == "$out" ]]
(cd "$tools"; sha256sum --strict -c manifest.sha256)
(cd "$old/recover"; echo '7995e66451d48fedc9762db0bb9b3aa81bded5b8d607d9a7d761040e52403b2f  files.sha256' | sha256sum -c -; sha256sum --strict -c files.sha256)
exec 9<"$root/build/.emucap-linux-slots/1.lock"
exec 8<"$root/build/.emucap-linux-slots/rec-1.lock"
flock -n 9 && flock -n 8 || exit 75
df -Pk "$out" | awk 'END {exit ($4 < 33554432)}'
mode=$1
budget=${X360_POLL_BUDGET:-0}
flush=${X360_FLUSH_RAM:-0}
policy=${X360_POLICY_SHA256:-}
if [[ -n "$policy" ]]; then
    [[ "$policy" =~ ^[0-9a-f]{64}$ && "$budget" == 2 && "$flush" == 1 && "${X360_RESERVE_CPU6:-0}" == 1 ]]
    case "$mode" in
        measure) file=policy-v1.json ;;
        framesproof) file=policy-frames.json ;;
        *) exit 64 ;;
    esac
    echo "$policy  $tools/$file" | sha256sum --strict -c -
elif [[ "$mode" == framesproof ]]; then
    exit 64
fi
[[ "$flush" =~ ^[01]$ ]]
[[ "$budget" == 0 || "$budget" =~ ^[12]$ && "$mode" != admit ]]
result=""
cores=2,3
quota=2
capture=2
code_args=()
if [[ ( "$mode" == measure || "$mode" == frames || "$mode" == framesproof ) && "${X360_RESERVE_CPU6:-0}" == 1 ]]; then
    exec 7<"$root/build/.emucap-linux-slots/3.lock"
    flock -n 7 || exit 75
    cores=2,3,6
    quota=3
    capture=6
fi
trial="$out/$mode-$(cat /proc/sys/kernel/random/uuid)"
case "$mode" in
  test) src="$trial"; mount_flags=",readonly" ;;
  build) src="$trial"; mount_flags="" ;;
  admit) src="$old/build-Dv26ceU5"; mount_flags=",readonly" ;;
  verify|frames|measure|framesproof|codebuild|code)
    if [[ "$mode" == code ]]; then
        [[ $# == 4 && $2 =~ ^codebuild-[0-9a-f-]{36}$ && $4 =~ ^[AB]$ ]]
        pair="$out/code-input-20261216-db67"
        [[ "$(realpath -e "$pair")" == "$pair" ]]
        (cd "$pair"; echo 'a27f60730af7b2ea1f2a1fb47184a2d77c6670848e45fa2db5d893f2eca58dd5  SHA256SUMS' | sha256sum -c -; sha256sum --strict -c SHA256SUMS)
        code_args=(--mount "type=bind,src=$pair,dst=/pair,readonly" -e VARIANT="$4")
    else
        [[ $# == 3 && $2 =~ ^build-[0-9a-f-]{36}$ ]]
    fi
    [[ $3 =~ ^[0-9a-f]{64}$ ]]
    src="$out/$2"
    [[ "$(realpath -e "$src")" == "$src" ]]
    mount_flags=",readonly"
    result="$3"
    ;;
  *) exit 64 ;;
esac
mkdir "$trial"
echo "$trial"
docker run --rm --init --pull=never --network=none --name "x360-$(basename "$trial")" -e MODE="$mode" \
    "${code_args[@]}" \
    -e X360_POLICY_SHA256="$policy" \
    -e X360_POLL_BUDGET="$budget" -e X360_FLUSH_RAM="$flush" -e BUILD_SHA="$result" -e CAPTURE_CPU="$capture" \
    --cpus="$quota" --cpuset-cpus="$cores" \
    --memory=6g --memory-swap=6g --pids-limit=1024 --shm-size=4g \
    --user "$(id -u):$(id -g)" --label helworks.emucap=true \
    --tmpfs /capture:rw,nosuid,nodev,noexec,size=1536m,mode=0700,uid="$(id -u)",gid="$(id -g)" \
    --mount "type=bind,src=$root,dst=$root,readonly" \
    --mount "type=bind,src=$old/recover,dst=/opt/helworks/private/x360/tools,readonly" \
    --mount "type=bind,src=$src,dst=/buildroot$mount_flags" \
    --mount "type=bind,src=$old/control-WGCJDves,dst=/control,readonly" \
    --mount "type=bind,src=$tools,dst=/harness,readonly" \
    --mount "type=bind,src=/usr,dst=/host,readonly" \
    --mount "type=bind,src=$trial,dst=/trial" \
    -e HOME=/trial/home -e LIBGL_ALWAYS_SOFTWARE=1 -e TZ=UTC -w /trial "$image" \
    timeout --signal=INT --kill-after=30 1500 bash -ec '
        umask 077
        mkdir /trial/home
        export PYTHONPATH=/opt/helworks/private/x360/tools
        if [[ "$MODE" == codebuild ]]; then
            exec nice -n 19 python3 -B -u /harness/code_build.py
        fi
        if [[ "$MODE" == test ]]; then
            if [[ "$X360_FLUSH_RAM" == 1 ]]; then
                nice -n 19 python3 -B -u /harness/test_flush.py
            fi
            cd /tmp
            exec nice -n 19 python3 -B -u /harness/budget.py
        fi
        if [[ "$MODE" == build ]]; then
            exec nice -n 19 python3 -B -u /harness/build_observer.py
        fi
        taskset -c "$CAPTURE_CPU" Xvfb -displayfd 7 -screen 0 1280x745x24 -nolisten tcp 7>display >xvfb.log 2>&1 &
        export HELWORKS_X360_XVFB_PID=$!
        for i in $(seq 100); do test -s display && break; sleep 0.1; done
        test -s display
        export DISPLAY=":$(head -1 display)"
        export PATH=/harness:$PATH
        if [[ "$MODE" == code ]]; then
            exec nice -n 19 python3 -B -u /harness/code_run.py
        fi
        exec python3 -B -u /harness/admit.py
    ' > "$trial/launch.log" 2>&1 || { tail -c 1300 "$trial/launch.log"; exit 1; }
if [[ "$mode" == test ]]; then
    cat "$trial/launch.log"
elif [[ "$mode" == build || "$mode" == codebuild ]]; then
    sha256sum "$trial"/jit-private/{result.json,xenia_canary}
elif [[ "$mode" == code ]]; then
    sha256sum "$trial/diagnostic.json"
elif [[ "$mode" == framesproof ]]; then
    sha256sum "$trial"/{proof,capture}.json
else
    sha256sum "$trial"/{diagnostic,capture}.json
fi
