#!/bin/zsh
# bt_rel.sh PKG BUILD [product] : as bt.sh, but the way the app is built for use (release)
cd "$1"
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer NO_COLOR=1 TERM=dumb
xcrun swift build -c release --scratch-path "$2" --product "${3:-exfat-doctor}" 2>&1 | sed $'s/\x1b\\[[0-9;]*m//g' | grep -E "(\.swift:[0-9]+:[0-9]+: (error|warning))|^Build|error:" | grep -v "^error: SwiftCompile" | sort -u | head -90
