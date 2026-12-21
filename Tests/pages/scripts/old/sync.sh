#!/bin/zsh
# sync.sh [new|before|old]: takes over the app's sources as they are now and builds the page tests.
#   new: F/pkg, or the package in the folder PKG if that is set, with the adapter New.swift
#   before: the app as it was when it was read for the second time (pages/before_review/pkg), with Before.swift
#   old: F/orig, the app before all of these changes, with Old.swift; it does not know the scenarios of Second.swift
F=/Volumes/Rescue/_rescue_work/logs/copier_fix_1211/fix2/mine/app
B=/private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad/pages_mine
W=${1:-new}
typeset -a A
case $W in
  old) P=$F/orig/Sources; K=$F/pages/pkg_old; A=(Old);;
  before) P=$F/pages/before_review/pkg/Sources; K=$F/pages/pkg_before; A=(Second Before);;
  new) P=${PKG:-$F/pkg}/Sources; K=$F/pages/pkg; A=(Second New);;
  *) echo "sync.sh [new|before|old]"; exit 2;;
esac
[[ -d $P/ExFATDoctorApp ]] || { echo "no package in ${P:h}"; exit 1 }
S=$K/Sources
mkdir -p $S/ExFATCore $S/exfat-doctor $S/PageTest
put() { cmp -s "$1" "$2" || cp -p "$1" "$2" }
put $F/pages/pkg/Package.swift $K/Package.swift
for f in $P/ExFATCore/*.swift; do put $f $S/ExFATCore/${f:t}; done
put $P/exfat-doctor/main.swift $S/exfat-doctor/main.swift
for f in $P/ExFATDoctorApp/*.swift; do [[ ${f:t} == App.swift ]] || put $f $S/PageTest/${f:t}; done
for f in main Scenarios Reviewed LastLook Mine $A; do put $F/pages/scripts/$f.swift $S/PageTest/$f.swift; done
# what the package does not have any more must not be built in
mkdir -p $F/pages/aside
for f in $S/ExFATCore/*.swift; do [[ -e $P/ExFATCore/${f:t} ]] || mv $f $F/pages/aside/$(date +%H%M%S)_${f:t}; done
for f in $S/PageTest/*.swift; do [[ -e $P/ExFATDoctorApp/${f:t} || -e $F/pages/scripts/${f:t} ]] || mv $f $F/pages/aside/$(date +%H%M%S)_${f:t}; done
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer NO_COLOR=1 TERM=dumb
# the library that plays the disks
cd $F/pages/scripts
if [[ ! vm.dylib -nt vm.c ]]; then
  mkdir -p ../aside
  xcrun clang -dynamiclib -arch arm64 -O2 -Wall -install_name vm.dylib -o vm_new.dylib vm.c || exit 1
  [[ -e vm.dylib ]] && mv vm.dylib ../aside/vm_$(date +%H%M%S).dylib
  mv vm_new.dylib vm.dylib
fi
cd $K
xcrun swift build --scratch-path $B/build_$W -c release 2>&1 | sed $'s/\x1b\\[[0-9;]*m//g' | grep -E "(\.swift:[0-9]+:[0-9]+: (error|warning))|^Build|error:" | grep -v "^error: SwiftCompile" | sort -u | head -60
