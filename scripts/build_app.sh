#!/bin/zsh
# build_app.sh - build "exFAT硬盘医生.app" (one app for Apple silicon and Intel Macs, macOS 13 or later)
# and put it, as .zip and .dmg, into dist/.
#
#   scripts/build_app.sh                 (SCRATCH=/some/dir to keep the build files elsewhere)
#
# Needs Xcode or the Command Line Tools with Swift 5.10 or later, and the two video helpers in VideoTools/bin
# (scripts/build_video_tools.sh builds them; they are kept, so that is needed only once).  The app is signed "ad hoc" (no Apple developer
# account): on other Macs the user allows it once in System Settings > Privacy & Security ("Open Anyway").
# With a Developer ID, sign with it instead and notarize (xcrun notarytool) to avoid that step.
set -euo pipefail
cd "${0:A:h}/.."
ROOT=$PWD
export DEVELOPER_DIR=${DEVELOPER_DIR:-/Applications/Xcode.app/Contents/Developer}
SCRATCH=${SCRATCH:-$ROOT/.build}
VERSION=$(sed -n 's/.*ExFATDoctorVersion = "\(.*\)".*/\1/p' Sources/ExFATCore/Report.swift)
NAME="exFAT硬盘医生"
DIST=$ROOT/dist
APP=$DIST/$NAME.app
STAMP=$(date +%Y%m%d_%H%M%S)

echo "== 1. compile (release, arm64 + x86_64), version $VERSION"
BUILD=(swift build -c release --arch arm64 --arch x86_64 --scratch-path "$SCRATCH")
"${BUILD[@]}"
BIN=$("${BUILD[@]}" --show-bin-path)
if [[ ! -x $BIN/ExFATDoctorApp || ! -x $BIN/exfat-doctor ]]; then echo "build output not found in $BIN"; exit 1; fi
for t in untrunc framecheck; do
  if [[ ! -x VideoTools/bin/$t ]]; then echo "VideoTools/bin/$t not found: run scripts/build_video_tools.sh first"; exit 1; fi
done

echo "== 2. assemble $APP"
mkdir -p "$DIST/older"
# earlier builds are moved aside, never deleted
for f in "$APP" "$DIST"/$NAME-*.zip(N) "$DIST"/$NAME-*.dmg(N); do
  if [[ -e $f ]]; then mv "$f" "$DIST/older/${f:t:r}_$STAMP.${f:e}"; fi
done
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
# The Swift package tool writes the oldest macOS that the app runs on into it as the SDK that it was made with, and macOS then shows it the way
# apps looked in those days (no glass, small square buttons).  The right number is put in instead, for both kinds of Mac; it still runs on 13.
SDK=$(xcrun --sdk macosx --show-sdk-version)
vtool -set-build-version macos 13.0 "$SDK" -replace -output "$SCRATCH/ExFATDoctor_$STAMP" "$BIN/ExFATDoctorApp"
cp "$SCRATCH/ExFATDoctor_$STAMP" "$APP/Contents/MacOS/ExFATDoctor"
for a in arm64 x86_64; do
  otool -l -arch $a "$APP/Contents/MacOS/ExFATDoctor" | grep -A4 LC_BUILD_VERSION | awk -v a=$a -v sdk="$SDK" \
    '/minos/ { m = $2 } /sdk/ { s = $2 } END { print "   " a ": runs on macOS " m " or later, made with SDK " s; exit !(m == "13.0" && s == sdk) }'
done
cp "$BIN/exfat-doctor" "$APP/Contents/MacOS/exfat-doctor"
# the video helpers, and the licences and sources that the licences require to go with them
cp VideoTools/bin/untrunc VideoTools/bin/framecheck "$APP/Contents/MacOS/"
OSS="$APP/Contents/Resources/开源组件"
mkdir -p "$OSS/licenses" "$OSS/source"
cp VideoTools/开源组件说明.txt "$OSS/说明.txt"
cp VideoTools/licenses/BUILD.txt "$OSS/"
cp VideoTools/licenses/*COPYING* VideoTools/licenses/*LICENSE* "$OSS/licenses/"
cp VideoTools/source/* VideoTools/framecheck.c scripts/build_video_tools.sh "$OSS/source/"
# the expert toolbox: the rescue's scripts (Toolbox/工具索引.md says what each does), and the project's own test scripts
TB="$APP/Contents/Resources/Toolbox"
mkdir -p "$TB/scripts/fixtures"
cp -R Toolbox/ "$TB/"
cp Tests/fixtures/*.py "$TB/scripts/fixtures/"
(cd / && /usr/bin/python3 -I "$ROOT/scripts/md2html.py" "$ROOT/docs/SOP.md" "$APP/Contents/Resources/SOP.html")
ICONSET=$SCRATCH/AppIcon_$STAMP.iconset
swift "$ROOT/scripts/make_icon.swift" "$ICONSET"
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns"
cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key><string>zh_CN</string>
  <key>CFBundleDisplayName</key><string>exFAT 硬盘医生</string>
  <key>CFBundleName</key><string>$NAME</string>
  <key>CFBundleExecutable</key><string>ExFATDoctor</string>
  <key>CFBundleIdentifier</key><string>local.exfatdoctor</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>CFBundleVersion</key><string>$VERSION</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.utilities</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSHumanReadableCopyright</key><string>检查大于 16 TiB 的 exFAT 硬盘，把文件安全地拷出来。只读取被检查的硬盘。</string>
  <key>NSRemovableVolumesUsageDescription</key><string>exFAT 硬盘医生需要读取外接硬盘上的文件，才能把它们安全地拷到另一块硬盘。它不会往被检查的硬盘上写任何东西。</string>
  <key>NSNetworkVolumesUsageDescription</key><string>exFAT 硬盘医生需要访问网络上的位置，才能把文件拷到那里。</string>
  <key>NSDesktopFolderUsageDescription</key><string>如果你选择把拷贝放在桌面上，exFAT 硬盘医生需要访问桌面文件夹。</string>
  <key>NSDocumentsFolderUsageDescription</key><string>如果你选择把拷贝放在“文稿”里，exFAT 硬盘医生需要访问“文稿”文件夹。</string>
  <key>NSDownloadsFolderUsageDescription</key><string>如果你选择把拷贝放在“下载”里，exFAT 硬盘医生需要访问“下载”文件夹。</string>
</dict>
</plist>
PLIST
plutil -lint "$APP/Contents/Info.plist"

echo "== 3. sign (ad hoc)"
for t in exfat-doctor untrunc framecheck; do codesign --force --sign - --timestamp=none "$APP/Contents/MacOS/$t"; done
codesign --force --sign - --timestamp=none "$APP"
codesign --verify --strict --verbose=1 "$APP"
lipo -info "$APP/Contents/MacOS/"*

echo "== 4. zip and dmg"
ditto -c -k --norsrc --noextattr --keepParent "$APP" "$DIST/$NAME-$VERSION.zip"
DMGROOT=$SCRATCH/dmgroot_$STAMP
mkdir -p "$DMGROOT"
ditto "$APP" "$DMGROOT/$NAME.app"
ln -s /Applications "$DMGROOT/应用程序"
cp "$APP/Contents/Resources/SOP.html" "$DMGROOT/使用说明（SOP）.html"
hdiutil create -quiet -volname "exFAT 硬盘医生 $VERSION" -srcfolder "$DMGROOT" -format UDZO "$DIST/$NAME-$VERSION.dmg"
ls -la "$DIST"
echo "done: $APP"
