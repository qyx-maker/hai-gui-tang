"""把登录页效果图修成纯净氛围底图（v3）。

v2 的低通填充会把 logo 的亮部一起放大成幽灵。v3 改为：
取登录框四周一圈像素的中位色作为底色，铺成上下微渐变（模拟台灯顶光），
再用宽羽化过渡。最终面板会盖住这块，只要没有可辨认的元素即可。
"""
from PIL import Image, ImageFilter, ImageEnhance
import random, statistics

SRC = "frontend/src/assets/investigation-room.png"
OUT = "frontend/src/assets/room-backdrop.png"

img = Image.open(SRC).convert("RGB")
W, H = img.size

box = (880, 20, 1600, 880)
bw, bh = box[2] - box[0], box[3] - box[1]

# 采样框外一圈：上、下、左、右各 40px 带
samples = []
for x in range(box[0], box[2], 8):
    for y in (box[1] - 20, box[1] - 40, box[3] + 20, box[3] + 40):
        y = max(1, min(H - 2, y))
        samples.append(img.getpixel((x, y)))
for y in range(box[1], box[3], 8):
    for x in (box[0] - 20, box[0] - 40, box[2] + 20, box[2] + 40):
        x = max(1, min(W - 2, x))
        samples.append(img.getpixel((x, y)))

base = tuple(int(statistics.median(c[i] for c in samples)) for i in range(3))
print("base color", base)

# 用真实桌面区域（报纸、木纹、碗沿）放大模糊后填充：保留暖色纹理，
# 避免中间出现一块纯黑，UI 半透明时能透出"桌面"层次。
fill = img.crop((0, 430, 770, 941)).resize((bw, bh), Image.LANCZOS)
fill = fill.filter(ImageFilter.GaussianBlur(16))
fill = ImageEnhance.Brightness(fill).enhance(1.08)
fill = ImageEnhance.Color(fill).enhance(0.8)

mask = Image.new("L", (bw, bh), 0)
mp = mask.load()
feather = 24
for y in range(bh):
    for x in range(bw):
        d = min(x, bw - 1 - x, y, bh - 1 - y)
        mp[x, y] = 255 if d >= feather else int(255 * (d / feather))

img.paste(fill, box[:2], mask)

# 只在接缝附近做局部模糊，把硬边揉开（全局羽化会漏出 logo 边缘）
seam = img.crop((box[0] - 40, box[1] - 40, box[2] + 40, box[3] + 40)).filter(
    ImageFilter.GaussianBlur(10)
)
img.paste(seam, (box[0] - 40, box[1] - 40))

img = img.filter(ImageFilter.GaussianBlur(0.4))
random.seed(7)
noise = Image.new("RGB", (W, H))
np_ = noise.load()
for y in range(0, H, 2):
    for x in range(0, W, 2):
        n = random.randint(-5, 5)
        for dy in (0, 1):
            for dx in (0, 1):
                if x + dx < W and y + dy < H:
                    np_[x + dx, y + dy] = (128 + n, 128 + n, 128 + n)
img = Image.blend(img, noise, 0.05)
img = ImageEnhance.Brightness(img).enhance(1.28)
img = ImageEnhance.Color(img).enhance(1.06)

img.save(OUT, optimize=True)
print("saved", OUT, img.size)
