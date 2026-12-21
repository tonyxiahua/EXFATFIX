#!/bin/zsh
# build_video_tools.sh - build the two video helpers that exFAT 硬盘医生 bundles (Apple silicon + Intel, macOS 13+):
#
#   untrunc     github.com/anthwlock/untrunc (GPL-2.0). Rebuilds the index of a video whose end is missing, using a
#               good video from the same camera as a model.  Three changes of ours (VideoTools/untrunc-exfatdoctor.patch):
#               it stops and says so when a video cannot be read or written; it reads the parameters of H.264 videos
#               right; it says where a long stretch is blank.
#   framecheck  VideoTools/framecheck.c. Decodes every picture and sound frame of a video and reports errors.
#
# Both are linked statically against a small FFmpeg (LGPL-2.1: decoders, parsers and demuxers only, no outside
# libraries, no hardware decoding) built from the official source package, so the app needs nothing installed on the
# Mac it runs on.
#
#   scripts/build_video_tools.sh FFMPEG_TARBALL UNTRUNC_GIT_CHECKOUT
#
#   FFMPEG_TARBALL        ffmpeg-8.1.4.tar.xz from https://ffmpeg.org/releases/ (its SHA-256 is checked below)
#   UNTRUNC_GIT_CHECKOUT  a git checkout of untrunc without local changes (the commit ends up in the version string)
#
# Writes VideoTools/bin/ (the two programs), VideoTools/source/ (the exact sources used, which the licences require
# to be passed on with the programs) and VideoTools/licenses/. Build files go to $SCRATCH (default .build/videotools);
# a finished FFmpeg build there is reused. ONLY_FFMPEG=1 stops after FFmpeg. Nothing is ever deleted.
set -euo pipefail
cd "${0:A:h}/.."
ROOT=$PWD
export DEVELOPER_DIR=${DEVELOPER_DIR:-/Applications/Xcode.app/Contents/Developer}
FF_TAR=${1:?usage: build_video_tools.sh FFMPEG_TARBALL UNTRUNC_GIT_CHECKOUT}
UNTRUNC=${2:?usage: build_video_tools.sh FFMPEG_TARBALL UNTRUNC_GIT_CHECKOUT}
FF_VER=8.1.4
FF_SHA256=8155bdaf6640bfcec206d543a152832d1737a225eb64edf7d9e4f912f0f04bac
MINOS=13.0
ARCHS=(arm64 x86_64)
SCRATCH=${SCRATCH:-$ROOT/.build/videotools}
OUT=$ROOT/VideoTools
JOBS=$(sysctl -n hw.ncpu)

echo "== 0. check the sources"
got=$(shasum -a 256 "$FF_TAR" | cut -d' ' -f1)
if [[ $got != $FF_SHA256 ]]; then echo "ffmpeg source package: SHA-256 $got, expected $FF_SHA256"; exit 1; fi
if [[ -n $(git -C "$UNTRUNC" status --porcelain) ]]; then echo "untrunc checkout has local changes: $UNTRUNC"; exit 1; fi
UNTR_COMMIT=$(git -C "$UNTRUNC" rev-parse HEAD)
UNTR_VER="v$(git -C "$UNTRUNC" rev-list --count HEAD)-$(git -C "$UNTRUNC" describe --always --abbrev=7)"
echo "ffmpeg $FF_VER ok, untrunc $UNTR_VER ($UNTR_COMMIT)"
mkdir -p "$SCRATCH"
SRC=$SCRATCH/ffmpeg-$FF_VER
if [[ ! -x $SRC/configure ]]; then tar -xJf "$FF_TAR" -C "$SCRATCH"; fi

# decoders, parsers and demuxers only; --disable-autodetect keeps out every library and framework of the build Mac
FF_FLAGS=(--disable-everything --disable-autodetect --disable-programs --disable-doc --disable-network
  --disable-avdevice --disable-avfilter --disable-swscale --disable-swresample --disable-debug
  --enable-static --disable-shared
  --enable-decoders --enable-parsers --enable-demuxers --enable-protocol=file)

for ARCH in $ARCHS; do
  PREFIX=$SCRATCH/ffmpeg-$ARCH
  if [[ -f $PREFIX/lib/libavcodec.a ]]; then echo "== 1. ffmpeg $ARCH: already built ($PREFIX)"; continue; fi
  echo "== 1. ffmpeg $ARCH"
  B=$SCRATCH/build-ffmpeg-$ARCH
  mkdir -p "$B"
  ASM=()
  # no nasm on this Mac: the Intel build goes without hand-written x86 code (slower decoding on Intel, same results)
  [[ $ARCH == x86_64 ]] && ASM=(--disable-x86asm)
  (cd "$B" && "$SRC/configure" --prefix="$PREFIX" --arch=$ARCH --target-os=darwin --enable-cross-compile \
      --cc="xcrun clang -arch $ARCH" --cxx="xcrun clang++ -arch $ARCH" \
      --extra-cflags="-mmacosx-version-min=$MINOS" --extra-ldflags="-mmacosx-version-min=$MINOS" \
      $ASM "${FF_FLAGS[@]}" > configure.log 2>&1 \
    && make -j$JOBS > make.log 2>&1 && make install > install.log 2>&1) \
    || { echo "ffmpeg $ARCH failed, see $B/*.log"; tail -20 "$B"/*.log; exit 1; }
done
[[ ${ONLY_FFMPEG:-0} == 1 ]] && { echo "ffmpeg done (ONLY_FFMPEG=1)"; exit 0; }

echo "== 2. untrunc $UNTR_VER and framecheck"
OURS=$OUT/untrunc-exfatdoctor.patch
TAG=$(shasum -a 256 "$OURS" | cut -c1-8)
USRC=$SCRATCH/untrunc-$UNTR_VER-$TAG           # a folder of its own for every version of the patch
if [[ ! -f $USRC/.patched ]]; then
  mkdir -p "$USRC"
  git -C "$UNTRUNC" archive --format=tar HEAD | tar -xf - -C "$USRC"
  patch -p1 -d "$USRC" < "$OURS"
  touch "$USRC/.patched"
fi
for ARCH in $ARCHS; do
  PREFIX=$SCRATCH/ffmpeg-$ARCH
  LIBS=($PREFIX/lib/libavformat.a $PREFIX/lib/libavcodec.a $PREFIX/lib/libavutil.a)
  PRIV=(${=$(sed -n 's/^Libs.private: //p' $PREFIX/lib/pkgconfig/libavcodec.pc $PREFIX/lib/pkgconfig/libavformat.pc $PREFIX/lib/pkgconfig/libavutil.pc | tr '\n' ' ')})
  UB=$SCRATCH/build-untrunc-$TAG-$ARCH
  mkdir -p "$UB"
  CXX=(xcrun clang++ -arch $ARCH -mmacosx-version-min=$MINOS -std=c++17 -O2 -D_FILE_OFFSET_BITS=64
       "-DUNTR_VERSION=\"$UNTR_VER, changed for exFAT Doctor ($TAG)\"" -isystem "$PREFIX/include")
  pids=()
  for f in $USRC/src/*.cpp $USRC/src/avc1/*.cpp $USRC/src/hvc1/*.cpp; do
    o=$UB/${${f#$USRC/src/}//\//_}.o           # avc1/nal.cpp and hvc1/nal.cpp must not share an object file
    "${CXX[@]}" -c "$f" -o "$o" & pids+=($!)
  done
  for p in $pids; do wait $p; done
  xcrun clang++ -arch $ARCH -mmacosx-version-min=$MINOS $UB/*.o $LIBS $PRIV -o "$UB/untrunc"
  xcrun clang -arch $ARCH -mmacosx-version-min=$MINOS -std=c11 -O2 -Wall -Wextra -isystem "$PREFIX/include" \
    "$OUT/framecheck.c" $LIBS $PRIV -o "$UB/framecheck"
done

echo "== 3. universal programs -> $OUT/bin"
mkdir -p "$OUT/bin"
for P in untrunc framecheck; do
  lipo -create $SCRATCH/build-untrunc-$TAG-{arm64,x86_64}/$P -output "$OUT/bin/$P"
  strip -x "$OUT/bin/$P"
  codesign --force --sign - --timestamp=none "$OUT/bin/$P"     # strip removed the linker's signature
done

echo "== 4. sources and licences"
mkdir -p "$OUT/source" "$OUT/licenses"
[[ -f $OUT/source/${FF_TAR:t} ]] || cp "$FF_TAR" "$OUT/source/"
[[ -f $OUT/source/untrunc-$UNTR_VER.tar.gz ]] || \
  git -C "$UNTRUNC" archive --format=tar.gz --prefix="untrunc-$UNTR_VER/" -o "$OUT/source/untrunc-$UNTR_VER.tar.gz" HEAD
cp "$OURS" "$OUT/source/"
cp "$UNTRUNC/COPYING" "$OUT/licenses/untrunc_COPYING_GPL-2.0.txt"
cp "$SRC/COPYING.LGPLv2.1" "$OUT/licenses/ffmpeg_COPYING.LGPLv2.1.txt"
cp "$SRC/LICENSE.md" "$OUT/licenses/ffmpeg_LICENSE.md"
cat > "$OUT/licenses/BUILD.txt" <<EOF
untrunc     $UNTR_VER, commit $UNTR_COMMIT (https://github.com/anthwlock/untrunc), GPL-2.0,
            changed: source/untrunc-exfatdoctor.patch (stops at read and write errors; H.264 parameters; blank stretches)
ffmpeg      $FF_VER (https://ffmpeg.org/releases/ffmpeg-$FF_VER.tar.xz, SHA-256 $FF_SHA256), LGPL-2.1 or later
framecheck  framecheck.c of exFAT 硬盘医生
built       $(date '+%Y-%m-%d %H:%M') with $(xcrun clang --version | head -1), for ${ARCHS[*]}, macOS $MINOS or later
ffmpeg configure flags (plus --arch, --cc and -mmacosx-version-min; the Intel build also --disable-x86asm):
  ${FF_FLAGS[*]}
How to rebuild: scripts/build_video_tools.sh with the two source packages in source/ (unpack the untrunc package
and run "git init && git add -A && git commit -m src" in it first, or build its src/*.cpp by hand as the script does;
the script puts the change in with "patch -p1").
EOF
lipo -info "$OUT/bin/untrunc" "$OUT/bin/framecheck"
otool -L "$OUT/bin/untrunc" "$OUT/bin/framecheck" | grep -v ':$'
ls -la "$OUT/bin" "$OUT/source" "$OUT/licenses"
"$OUT/bin/untrunc" -V || true
echo "done"
