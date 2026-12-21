#!/bin/zsh
# like b.sh, but with the build folder on the internal disk (Rescue is busy with the testers)
cd ${EXFAT_REPO:?}
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer NO_COLOR=1 TERM=dumb
xcrun swift build --scratch-path ${EXFAT_TEST_SCRATCH:?}/build_app --product "${1:-exfat-doctor}" "${@:2}" 2>&1 | sed $'s/\x1b\\[[0-9;]*m//g' | grep -E "(\.swift:[0-9]+:[0-9]+: (error|warning))|^Build|error:" | grep -v "^error: SwiftCompile" | sort -u | head -90
