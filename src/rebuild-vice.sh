#!/usr/bin/env zsh

source "$(dirname "$0")/source.sh"

pushd "$VICE_SRC_SVN" || exit
mkdir -p install

# gtk ui
./autogen.sh && ./configure --enable-debug --prefix=$(pwd)/install && make && make install

# sdl2 ui
# ./autogen.sh && ./configure --enable-sdl2ui --enable-debug --prefix="$(pwd)/install" && make -j 8 && make install



popd