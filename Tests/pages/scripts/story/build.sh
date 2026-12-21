#!/bin/zsh
# build.sh PROJECT SCRATCH : the app as it is in PROJECT, with the test code of Story.swift in a copy of its sources: SCRATCH/story.app.
# It has a bundle id of its own (its settings are not the installed app's).  PROJECT is only read.
set -e
P=${1:A}; B=$2; H=${0:A:h}
mkdir -p $B; cd /
/usr/bin/python3 -I -B $H/make.py $P $B/src
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer NO_COLOR=1 TERM=dumb
cd $B/src
swift build -c debug --arch arm64 --scratch-path $B/build 2>&1 | grep -E "error:|^Build|Compiling.*error" || true
BIN=$(swift build -c debug --arch arm64 --scratch-path $B/build --show-bin-path)
[[ -x $BIN/ExFATDoctorApp && -x $BIN/exfat-doctor ]]
A=$B/story.app; C=$A/Contents
mkdir -p $C/MacOS $C/Resources/Toolbox/scripts/fixtures
vtool -set-build-version macos 13.0 $(xcrun --sdk macosx --show-sdk-version) -replace -output $B/ExFATDoctor $BIN/ExFATDoctorApp 2>/dev/null
cp -f $B/ExFATDoctor $C/MacOS/ExFATDoctor; cp -f $BIN/exfat-doctor $C/MacOS/exfat-doctor
cp -f $P/VideoTools/bin/untrunc $P/VideoTools/bin/framecheck $C/MacOS/
cp -R $P/Toolbox/ $C/Resources/Toolbox/; cp $P/Tests/fixtures/*.py $C/Resources/Toolbox/scripts/fixtures/
(cd / && /usr/bin/python3 -I -B $P/scripts/md2html.py $P/docs/SOP.md $C/Resources/SOP.html)
V=$(sed -n 's/.*ExFATDoctorVersion = "\(.*\)".*/\1/p' $P/Sources/ExFATCore/Report.swift)
cat > $C/Info.plist <<END
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>ExFATDoctor</string><key>CFBundleIdentifier</key><string>local.exfatdoctor.story</string>
<key>CFBundleName</key><string>exFAT 硬盘医生</string><key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>$V</string><key>CFBundleVersion</key><string>$V</string>
<key>CFBundleDevelopmentRegion</key><string>zh_CN</string><key>LSMinimumSystemVersion</key><string>13.0</string><key>NSHighResolutionCapable</key><true/>
</dict></plist>
END
for t in exfat-doctor untrunc framecheck; do codesign --force --sign - --timestamp=none $C/MacOS/$t 2>/dev/null; done
codesign --force --sign - --timestamp=none $A 2>/dev/null
echo "built: $A"
