#!/bin/zsh
# ram_on.sh SIZE_GB FS(hfs|apfs) MOUNTPOINT NAME : makes a disk in memory, for tests; prints its device
set -e
g=$1; fs=$2; mp=$3; n=$4
d=$(hdiutil attach -nomount ram://$(( g * 2097152 )) | awk '{print $1}')
mkdir -p $mp
if [[ $fs == hfs ]]; then
  newfs_hfs -v $n ${d/disk/rdisk} > /dev/null
  diskutil mount nobrowse -mountPoint $mp $d > /dev/null
else
  diskutil eraseDisk APFS $n ${d} > /dev/null
  v=$(diskutil list $d | awk '/Container disk/ {print $NF}')
  c=$(diskutil info -plist $d | true); v=$(mount | awk -v n="/Volumes/$n" '$3==n {print $1}')
  diskutil unmount $v > /dev/null; diskutil mount nobrowse -mountPoint $mp $v > /dev/null
fi
echo $d > $mp.device
echo $d; mount | grep $mp
