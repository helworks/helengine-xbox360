#!/bin/bash
# Only the private lease slot is writable. All compiler scratch is in its tmpfs.
set -euo pipefail
export PATH=/opt/devkitpro/devkitPPC/bin:$PATH
cd /slot/ram
export TMPDIR=$PWD
exec 2>/slot/native.log
machine=(-mcpu=powerpc -m32 -mbig-endian -mno-eabi -msdata=none -mno-altivec -mhard-float -mstrict-align)
flags=("${machine[@]}" -fno-builtin -fno-stack-protector -fno-asynchronous-unwind-tables -fno-pic
       -fno-common -O2 -std=c++20 -fno-exceptions -frtti -fno-threadsafe-statics -fno-unwind-tables
       -Icore -Iguest -w)
tar xf /slot/source.tar
mapfile -t objects < objects.txt
mkdir -p game
if [[ -e libhelcore.a ]]; then
    # Link probe only. The old Demo Disc has no Harness registration.
    core=libhelcore.a
else
    # Any transitive dependency on an editable header would invalidate the fixed object.
    powerpc-eabi-g++ "${flags[@]}" -MD -MF engine.d -c engine.cpp -o engine.o
    if grep -Eq '[/ ]Harness(SceneComponent|State)\.hpp' engine.d; then
        echo 'The fixed engine depends on gameplay' >&2
        exit 1
    fi
    core=engine.o
fi
echo ready
while read -r edit; do
    [[ $edit =~ ^edit-[0-9]+$ ]]
    out=/slot/$edit
    cp "$out"/Harness*.{cpp,hpp} game/
    powerpc-eabi-g++ "${flags[@]}" -c gameplay.cpp -o gameplay.o
    powerpc-eabi-g++ "${machine[@]}" -nostdlib -nostartfiles -T guest/link.ld -o game.elf \
        "${objects[@]}" gameplay.o "$core" -lstdc++ -lsupc++ -lm -lgcc
    powerpc-eabi-nm -n game.elf > "$out/game.nm"
    powerpc-eabi-objdump -d --disassemble=_ZN21HarnessSceneComponent11PresentCodeEv game.elf > "$out/present.txt"
    cp game.elf "$out/"
    echo "$edit"
done
