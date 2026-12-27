# -*- mode: python ; coding: utf-8 -*-

import ctypes.util
import os
import re

block_cipher = None

# Read version dynamically from k40_whisperer.py
_version = '0.0'
_src_file = os.path.join(SPECPATH, 'k40_whisperer.py')
with open(_src_file, 'r', encoding='utf-8', errors='replace') as _f:
    _match = re.search(r"^version\s*=\s*['\"]([^'\"]+)['\"]", _f.read(), re.MULTILINE)
    if _match:
        _version = _match.group(1)

# Bundle libusb-1.0.dylib when available so the .app works out of the box on macOS
_binaries = []
_libusb_candidates = [
    '/opt/homebrew/lib/libusb-1.0.dylib',
    '/usr/local/lib/libusb-1.0.dylib',
]
_found_libusb = ctypes.util.find_library('usb-1.0')
if _found_libusb and os.path.exists(_found_libusb):
    _libusb_candidates.insert(0, _found_libusb)

for _candidate in _libusb_candidates:
    if os.path.isfile(_candidate):
        _binaries.append((os.path.realpath(_candidate), '.'))
        break

a = Analysis(
    ['k40_whisperer.py'],
    pathex=[SPECPATH],
    binaries=_binaries,
    datas=[],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='k40_whisperer',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
)

app = BUNDLE(
    exe,
    name='K40 Whisperer.app',
    icon='emblem.icns',
    bundle_identifier='com.scorchworks.k40_whisperer',
    info_plist={
        'NSPrincipalClass': 'NSApplication',
        'NSAppleScriptEnabled': False,
        'NSHighResolutionCapable': True,
        'NSRequiresAquaSystemAppearance': True,
        'CFBundleGetInfoString': 'Scorch Works',
        'CFBundleIdentifier': 'com.scorchworks.k40_whisperer',
        'CFBundleName': 'K40 Whisperer',
        'CFBundleDisplayName': 'K40 Whisperer',
        'NSHumanReadableCopyright': 'Copyright © 2017-2026, Scorch Works, GNU General Public License',
        'CFBundleVersion': _version,
        'CFBundleShortVersionString': _version,
    },
)
