#!/bin/zsh
# build one product of the app project and show only errors and warnings
cd /Volumes/Rescue/_rescue_work/ExFATDoctor
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer NO_COLOR=1 TERM=dumb
xcrun swift build --product "${1:-exfat-doctor}" "${@:2}" 2>&1 | sed $'s/\x1b\\[[0-9;]*m//g' | grep -E "(\.swift:[0-9]+:[0-9]+: (error|warning))|^Build|error:" | grep -v "^error: SwiftCompile" | sort -u | head -90
