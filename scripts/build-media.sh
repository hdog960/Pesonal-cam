#!/usr/bin/env bash
# Run under MSYS2 UCRT64 from the pinned unpacked release tarballs.
set -euo pipefail
root=$(cd -- "$1" && pwd)
prefix="$root/prefix"
mkdir -p "$prefix"
export PKG_CONFIG_PATH="$prefix/lib/pkgconfig"

cd "$root/opus-1.6.1"
./configure --prefix="$prefix" --disable-shared --enable-static --disable-doc --disable-extra-programs
make -j4
make install

cd "$root/libvpx-1.17.0"
./configure --prefix="$prefix" --target=x86_64-win64-gcc --as=nasm --enable-vp8 --disable-vp9 \
  --enable-realtime-only --disable-examples --disable-tools --disable-unit-tests --disable-docs \
  --disable-webm-io --disable-shared --enable-static
make -j4
make install

cd "$root/ffmpeg-9.1"
./configure --prefix="$root/installed" --arch=x86_64 --target-os=mingw32 \
  --disable-gpl --disable-nonfree --disable-autodetect --disable-network --disable-doc --disable-programs \
  --enable-shared --disable-static --disable-everything --enable-avdevice --enable-indev=dshow \
  --enable-libopus --enable-libvpx --enable-encoder=libopus,libvpx_vp8 \
  --enable-filter=aformat,aresample \
  --enable-decoder=libopus,libvpx_vp8,vp8,mjpeg,rawvideo,h264,pcm_s16le,pcm_s24le,pcm_s32le,pcm_f32le,pcm_u8 \
  --enable-parser=h264,mjpeg,vp8,opus --enable-w32threads --disable-pthreads \
  --extra-cflags="-I$prefix/include" --extra-ldflags="-L$prefix/lib -static-libgcc" \
  --pkg-config-flags=--static
make -j4
make install
