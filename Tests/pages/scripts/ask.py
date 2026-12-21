#!/usr/bin/python3 -I
"""Stands in for the program of macOS that asks for an administrator's password (tests only).  The first line of the file
$HOME/answer.txt says what the person does: "yes" - the command is run, as the same user; else the question is put away."""
import os, re, shlex, subprocess, sys
text = sys.argv[sys.argv.index("-e") + 1]
m = re.match(r'do shell script "((?:[^"\\]|\\.)*)" with prompt "((?:[^"\\]|\\.)*)" with administrator privileges$', text, re.S)
if not m:
    sys.exit("execution error: not understood: " + text[:200])
answer = open(os.environ["HOME"] + "/answer.txt").read().strip()
if answer != "yes":
    sys.stderr.write("0:0: execution error: User canceled. (-128)\n")
    sys.exit(1)
command = re.sub(r"\\(.)", r"\1", m.group(1), flags=re.S)
# (macOS takes the test library away from its own programs, this one and the shell: the tool gets it back)
sys.exit(subprocess.call(["/bin/sh", "-c", "DYLD_INSERT_LIBRARIES=" + shlex.quote(os.environ["VM_LIB"]) + " " + command]))
