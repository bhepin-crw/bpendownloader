"""Wrap a PyInstaller one-folder build into one self-extracting EXE.

The wrapper extracts the payload once to
%LOCALAPPDATA%\\XenforoThreadArchiver\\<product>\\<payload-hash>\\
and starts the cached EXE directly on later runs.
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import tempfile
import zipfile

CSC = r'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe'
FW = r'C:\Windows\Microsoft.NET\Framework64\v4.0.30319'


def build(payload_dir, inner_name, product, display_name, splash, output):
    root_dir = os.path.dirname(os.path.abspath(__file__))
    template = open(os.path.join(root_dir, 'wrapper_launcher.cs'), 'r',
                    encoding='utf-8').read()
    tmp = tempfile.mkdtemp(prefix='xfa_wrap_')
    try:
        zip_path = os.path.join(tmp, 'payload.zip')
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED,
                             compresslevel=6) as z:
            for base, dirs, files in os.walk(payload_dir):
                for name in files:
                    full = os.path.join(base, name)
                    rel = os.path.relpath(full, payload_dir)
                    arc = inner_name if (os.path.dirname(rel) == ''
                                         and rel.lower().endswith('.exe')) else rel
                    z.write(full, arc)
        tag = hashlib.sha256(open(zip_path, 'rb').read()).hexdigest()[:16]
        cs = (template.replace('__PRODUCT__', product)
                      .replace('__TAG__', tag)
                      .replace('__INNER_EXE__', inner_name)
                      .replace('__DISPLAY_NAME__', display_name))
        cs_path = os.path.join(tmp, 'wrapper.cs')
        open(cs_path, 'w', encoding='utf-8').write(cs)
        cmd = [
            CSC, '/nologo', '/target:winexe', '/optimize+',
            '/out:' + os.path.abspath(output),
            '/r:' + os.path.join(FW, 'System.IO.Compression.dll'),
            '/r:' + os.path.join(FW, 'System.IO.Compression.FileSystem.dll'),
            '/r:' + os.path.join(FW, 'System.Windows.Forms.dll'),
            '/r:' + os.path.join(FW, 'System.Drawing.dll'),
            '/resource:' + zip_path + ',payload.zip',
            '/resource:' + os.path.abspath(splash) + ',splash.png',
            cs_path,
        ]
        subprocess.check_call(cmd)
        print('wrapped %s -> %s (%d bytes, tag %s)' % (
            payload_dir, output, os.path.getsize(output), tag))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--payload-dir', required=True)
    ap.add_argument('--inner-name', required=True)
    ap.add_argument('--product', required=True)
    ap.add_argument('--display-name', required=True)
    ap.add_argument('--splash', required=True)
    ap.add_argument('--output', required=True)
    a = ap.parse_args()
    build(a.payload_dir, a.inner_name, a.product, a.display_name,
          a.splash, a.output)


if __name__ == '__main__':
    main()
