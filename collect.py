"""Puts uxplay.exe, the parts of GStreamer it uses and every DLL they need into
one folder, so that it runs without MSYS2.

    collect.py <msys2 prefix> <uxplay.exe> <folder>
    collect.py --try <folder> <gst-inspect-1.0.exe>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

PLUGINS = """app audioconvert audioparsers audioresample autodetect
coreelements d3d11 d3d12 directsound imagefreeze jpeg level libav mediafoundation
pango playback typefindfunctions videoconvertscale videofilter
videoparsersbad volume wasapi wasapi2""".split()
PARTS = """avdec_h264 avdec_aac avdec_alac h264parse decodebin playbin3
autovideosink d3d11videosink d3d11h264dec autoaudiosink wasapi2sink
directsoundsink audioresample volume videoconvert appsrc""".split()
MUST = "app coreelements libav playback autodetect videoparsersbad d3d11 " \
       "audioconvert audioresample volume level videoconvertscale".split()


def needs(path):
    import pefile
    pe = pefile.PE(path, fast_load=True)
    pe.parse_data_directories([1, 13])
    out = [e.dll.decode() for e in getattr(pe, "DIRECTORY_ENTRY_IMPORT", [])]
    out += [e.dll.decode() for e in
            getattr(pe, "DIRECTORY_ENTRY_DELAY_IMPORT", [])]
    pe.close()
    return out


def collect(prefix, exe, to):
    plugins = os.path.join(to, "lib", "gstreamer-1.0")
    os.makedirs(plugins)
    todo = [shutil.copy2(exe, to)]
    for name in PLUGINS:
        path = os.path.join(prefix, "lib", "gstreamer-1.0",
                            f"libgst{name}.dll")
        if os.path.isfile(path):
            todo.append(shutil.copy2(path, plugins))
        elif name in MUST:
            sys.exit("missing: " + name)
        else:
            print("not there:", name)
    todo.append(shutil.copy2(os.path.join(
        prefix, "libexec", "gstreamer-1.0", "gst-plugin-scanner.exe"), to))
    home = {n.lower(): n for n in os.listdir(os.path.join(prefix, "bin"))}
    seen = set()
    while todo:
        for dll in needs(todo.pop()):
            key = dll.lower()
            if key in home and key not in seen:
                seen.add(key)
                todo.append(shutil.copy2(os.path.join(
                    prefix, "bin", home[key]), to))
    shutil.copy2("src/LICENSE", os.path.join(to, "LICENSE-UxPlay.txt"))
    shutil.copy2("packages.txt", os.path.join(to, "msys2-packages.txt"))
    shutil.copytree(os.path.join(prefix, "share", "licenses"),
                    os.path.join(to, "licenses"))
    size = sum(os.path.getsize(os.path.join(d, f))
               for d, _s, fs in os.walk(to) for f in fs)
    print(len(seen), "DLLs,", size >> 20, "MB")


def attempt(folder, inspect):
    folder = os.path.abspath(folder)
    home = tempfile.mkdtemp()
    root = os.environ["SystemRoot"]
    env = {"SystemRoot": root, "PATH": root + "\\System32", "TEMP": home,
           "TMP": home, "HOME": home, "USERPROFILE": home, "APPDATA": home,
           "LOCALAPPDATA": home,
           "GST_PLUGIN_SYSTEM_PATH_1_0": folder + "\\lib\\gstreamer-1.0",
           "GST_PLUGIN_SCANNER": folder + "\\gst-plugin-scanner.exe",
           "GST_REGISTRY_1_0": home + "\\registry.bin"}
    # Every part for the picture and the sound loads, with these DLLs only
    look = shutil.copy2(inspect, home)
    lost = [n for n in PARTS if subprocess.run(
        [look, n], env=dict(env, PATH=folder + ";" + env["PATH"]),
        capture_output=True, timeout=90).returncode]
    print("parts that do not load:", lost)
    if set(lost) - {"d3d11h264dec"}:    # a computer without a graphics card
        sys.exit(1)
    exe = os.path.join(folder, "uxplay.exe")
    print(subprocess.run([exe, "-h"], env=env, capture_output=True, text=True,
                         timeout=60).stdout[:200])
    try:                                # it runs until it is ended
        p = subprocess.run([exe, "-n", "Try", "-nh", "-vs", "fakesink", "-as",
                            "fakesink"], env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=40)
        print(p.stdout.decode("utf-8", "replace"))
        sys.exit(f"it ended by itself: {p.returncode}")
    except subprocess.TimeoutExpired as exc:
        said = (exc.stdout or b"").decode("utf-8", "replace")
    print(said)
    if "Initialized server socket" not in said or \
            re.search(r"\berror\b|\*\*\*|failed|missing", said, re.I):
        sys.exit("it said that something is wrong")


if sys.argv[1] == "--try":
    attempt(*sys.argv[2:])
else:
    collect(*sys.argv[1:])
