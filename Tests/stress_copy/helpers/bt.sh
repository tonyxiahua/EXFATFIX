#!/bin/zsh
# bt.sh PKG BUILD [product] : builds a package, prints only errors and warnings
cd "$1"
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer NO_COLOR=1 TERM=dumb
xcrun swift build --scratch-path "$2" --product "${3:-exfat-doctor}" 2>&1 | sed $'s/\x1b\\[[0-9;]*m//g' | grep -E "(\.swift:[0-9]+:[0-9]+: (error|warning))|^Build|error:" | grep -v "^error: SwiftCompile" | sort -u | head -90
