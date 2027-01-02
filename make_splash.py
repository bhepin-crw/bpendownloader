"""Build-time splash images for the XenForo Thread Archiver.

PyInstaller's bootloader splash needs a PNG; nothing here is bundled into the
app at runtime. Run before pyinstaller:  python make_splash.py
Produces splash_blue.png (archiver) and splash_green.png (manager).
"""
from PIL import Image, ImageDraw, ImageFont

W, H = 520, 300
FONT_DIR = r'C:\Windows\Fonts'
TFONT = FONT_DIR + r'\tahoma.ttf'
TFONT_B = FONT_DIR + r'\tahomabd.ttf'

BLUE = {
    'body': (74, 143, 224), 'body_bot': (26, 79, 158),
    'bar_top': (106, 167, 234), 'bar_bot': (15, 63, 143),
    'edge': (8, 41, 95), 'title': (255, 255, 255),
    'head': (255, 255, 255), 'sub': (219, 233, 255),
    'status': (255, 255, 255), 'ver': (219, 233, 255),
}
GREEN = {
    'body': (236, 233, 216), 'body_bot': (236, 233, 216),
    'bar_top': (79, 155, 79), 'bar_bot': (47, 107, 52),
    'edge': (30, 77, 35), 'title': (255, 255, 255),
    'head': (0, 0, 0), 'sub': (64, 64, 64),
    'status': (0, 0, 0), 'ver': (64, 64, 64),
}


def font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


def draw(c, path, titlebar, heading, version):
    img = Image.new('RGB', (W, H), c['body'])
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / max(1, H - 1)
        col = tuple(int(c['body'][k] + (c['body_bot'][k] - c['body'][k]) * t) for k in range(3))
        d.line([(0, y), (W, y)], fill=col)

    # Frame.
    for i in range(2):
        d.rectangle([i, i, W - 1 - i, H - 1 - i], outline=c['edge'])

    # Title bar.
    bar_h = 24
    for y in range(bar_h):
        t = y / max(1, bar_h - 1)
        col = tuple(int(c['bar_top'][k] + (c['bar_bot'][k] - c['bar_top'][k]) * t) for k in range(3))
        d.line([(2, y + 2), (W - 3, y + 2)], fill=col)
    d.line([(2, bar_h + 1), (W - 3, bar_h + 1)], fill=c['edge'])
    d.text((10, 7), titlebar,
           font=font(TFONT_B, 11), fill=c['title'])

    head_font = font(TFONT_B, 17)
    sub_font = font(TFONT, 11)
    small_font = font(TFONT, 9)
    w_head = d.textlength(heading, font=head_font)
    d.text(((W - w_head) / 2, 92), heading, font=head_font, fill=c['head'])
    sub = 'Preparing the archive tool'
    w_sub = d.textlength(sub, font=sub_font)
    d.text(((W - w_sub) / 2, 122), sub, font=sub_font, fill=c['sub'])

    d.line([(W / 2 - 80, 152), (W / 2 + 80, 152)], fill=c['sub'])

    status = 'Unpacking, please wait...'
    w_status = d.textlength(status, font=sub_font)
    d.text(((W - w_status) / 2, 170), status, font=sub_font, fill=c['status'])

    ver = version
    w_ver = d.textlength(ver, font=small_font)
    d.text(((W - w_ver) / 2, H - 32), ver, font=small_font, fill=c['ver'])

    img.save(path)
    print('wrote %s %dx%d' % (path, W, H))


draw(BLUE, 'splash_blue.png', "Bluepencil's XenForo Thread Archiver",
     'XENFORO THREAD ARCHIVER', 'version 1.4')
draw(GREEN, 'splash_green.png', 'Xenforo Thread Manager',
     'XENFORO THREAD MANAGER', 'version 1.4m')
