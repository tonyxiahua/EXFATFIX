#!/bin/zsh
# like b.sh, but with the build folder on the internal disk (Rescue is busy with the testers)
cd /Volumes/Rescue/_rescue_work/ExFATDoctor
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer NO_COLOR=1 TERM=dumb
xcrun swift build --scratch-path /private/tmp/claude-501/-Volumes-Expansion/3700ea3e-abe1-470e-bff6-30e18b5cf59c/scratchpad/build_app --product "${1:-exfat-doctor}" "${@:2}" 2>&1 | sed $'s/\x1b\\[[0-9;]*m//g' | grep -E "(\.swift:[0-9]+:[0-9]+: (error|warning))|^Build|error:" | grep -v "^error: SwiftCompile" | sort -u | head -90
