#!/bin/bash
# One cold boot per immutable output directory, no recorder or native state import.
set -euo pipefail
umask 077
host=/home/helena/dev/helworks-emu
out=/mnt/media_8tb_2/helworks-runs/x360-harness
old=/mnt/media_4tb_1/helworks-runs/x360-pause
tools=$(realpath -e "$(dirname "$0")")
code=$out/tools-20261216-code-4
pair=$out/code-input-20261216-db67
jit=$out/codebuild-e55ec6a0-35dd-4ae6-9d6e-9b7dc36c151b
image=sha256:43031fd895a2fbd55371dcf9153e888607d00feb66db6a40e74a045b7090e480
mountpoint -q /mnt/media_4tb_1 && mountpoint -q /mnt/media_8tb_2 || exit 1
[[ "$tools" == "$out"/tools-replay-* && $(realpath -e "$out") == "$out" ]]
exec 9<"$host/build/.emucap-linux-slots/1.lock"
exec 8<"$host/build/.emucap-linux-slots/rec-1.lock"
flock -n 9 && flock -n 8 || exit 75
df -Pk "$out" | awk 'END {exit ($4 < 33554432)}'
(cd "$tools"; sha256sum --strict --quiet -c manifest.sha256)
(cd "$code"; echo 'bd3e27d68a957283e258cced59f6649ec03cfb30d39fdf49959f5aea530cbd16  manifest.sha256' | sha256sum -c -; sha256sum --strict --quiet -c manifest.sha256)
(cd "$old/recover"; echo '7995e66451d48fedc9762db0bb9b3aa81bded5b8d607d9a7d761040e52403b2f  files.sha256' | sha256sum -c -; sha256sum --strict --quiet -c files.sha256)
(cd "$pair"; echo 'a27f60730af7b2ea1f2a1fb47184a2d77c6670848e45fa2db5d893f2eca58dd5  SHA256SUMS' | sha256sum -c -; sha256sum --strict --quiet -c SHA256SUMS)
trial="$out/replay-$(cat /proc/sys/kernel/random/uuid)"
mkdir "$trial"
echo "$trial"
python3 -B "$tools/timeline.py" "$@" > "$trial/plan.json"
docker run --rm --init --pull=never --network=none --name "x360-$(basename "$trial")" \
    -e MODE=code -e VARIANT=A -e X360_POLL_BUDGET=2 -e CAPTURE_CPU=2 \
    -e BUILD_SHA=3eae7ea9c8e66f07d76395d2b272ec79e820f61190e07b896eb0256a552e39c0 \
    --cpus=2 --cpuset-cpus=2,3 --memory=6g --memory-swap=6g --pids-limit=1024 --shm-size=4g \
    --user "$(id -u):$(id -g)" --label helworks.emucap=true \
    --mount "type=bind,src=$host,dst=$host,readonly" \
    --mount "type=bind,src=$old/recover,dst=/opt/helworks/private/x360/tools,readonly" \
    --mount "type=bind,src=$jit,dst=/buildroot,readonly" \
    --mount "type=bind,src=$pair,dst=/pair,readonly" \
    --mount "type=bind,src=$code,dst=/harness,readonly" \
    --mount "type=bind,src=$tools,dst=/replay,readonly" \
    --mount "type=bind,src=/usr,dst=/host,readonly" \
    --mount "type=bind,src=$trial,dst=/trial" \
    -e HOME=/trial/home -e LIBGL_ALWAYS_SOFTWARE=1 -e TZ=UTC -w /trial "$image" \
    timeout --signal=INT --kill-after=30 900 bash -ec '
        umask 077
        mkdir /trial/home
        export PYTHONPATH=/harness:/opt/helworks/private/x360/tools
        taskset -c 2 Xvfb -displayfd 7 -screen 0 1280x745x24 -nolisten tcp 7>display >xvfb.log 2>&1 &
        export HELWORKS_X360_XVFB_PID=$!
        for i in $(seq 100); do test -s display && break; sleep 0.1; done
        test -s display
        export DISPLAY=":$(head -1 display)"
        export PATH=/harness:$PATH
        exec nice -n 19 python3 -B -u /replay/run.py
    ' > "$trial/launch.log" 2>&1 || { tail -c 1400 "$trial/launch.log"; exit 1; }
sha256sum "$trial"/{plan,diagnostic}.json
