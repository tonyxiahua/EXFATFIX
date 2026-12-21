#!/bin/zsh
# build.sh PROJECT SCRATCH : takes over the app's sources as they are in PROJECT (App.swift left out) and builds the page tests in SCRATCH.
# What the project does not have any more is moved to SCRATCH/aside, nothing is deleted.
P=$1/Sources; B=$2; H=${0:A:h}
[[ -d $P/ExFATDoctorApp ]] || { echo "no project in $1"; exit 1 }
S=$B/pkg/Sources
mkdir -p $S/ExFATCore $S/exfat-doctor $S/PageTest $B/aside
put() { cmp -s "$1" "$2" || cp -p "$1" "$2" }
put $H/../Package.swift $B/pkg/Package.swift
for f in $P/ExFATCore/*.swift; do put $f $S/ExFATCore/${f:t}; done
put $P/exfat-doctor/main.swift $S/exfat-doctor/main.swift
for f in $P/ExFATDoctorApp/*.swift; do [[ ${f:t} == App.swift ]] || put $f $S/PageTest/${f:t}; done
for f in main Scenarios Reviewed LastLook Mine Second Third Fourth Walk Seen; do put $H/$f.swift $S/PageTest/$f.swift; done
for f in $S/ExFATCore/*.swift; do [[ -e $P/ExFATCore/${f:t} ]] || mv $f $B/aside/$(date +%H%M%S)_${f:t}; done
for f in $S/PageTest/*.swift; do [[ -e $P/ExFATDoctorApp/${f:t} || -e $H/${f:t} ]] || mv $f $B/aside/$(date +%H%M%S)_${f:t}; done
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer NO_COLOR=1 TERM=dumb
# the library that plays the disks is not kept in the repository: made here when it is missing or older than its source
[[ $H/vm.dylib -nt $H/vm.c ]] || xcrun clang -dynamiclib -O2 -o $H/vm.dylib $H/vm.c || { echo "error: vm.dylib could not be built"; exit 1 }
cd $B/pkg
xcrun swift build --scratch-path $B/build -c release 2>&1 | sed $'s/\x1b\\[[0-9;]*m//g' | grep -E "(\.swift:[0-9]+:[0-9]+: (error|warning))|^Build|error:" | grep -v "^error: SwiftCompile" | sort -u | head -60
