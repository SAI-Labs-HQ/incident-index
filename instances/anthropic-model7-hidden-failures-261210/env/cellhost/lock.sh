#!/bin/sh
# usage: lock.sh <wasmtime version>; pins every wasmtime crate to that exact release (an unpinned build takes 2.0.2)
set -e
sed -i "s/wasmtime = { version = \"=[0-9.]*\"/wasmtime = { version = \"=$1\"/" Cargo.toml
rm -f Cargo.lock; cargo generate-lockfile
for c in runtime cranelift environ jit jit-debug asm-macros; do cargo update -q -p "wasmtime-$c" --precise "$1"; done
