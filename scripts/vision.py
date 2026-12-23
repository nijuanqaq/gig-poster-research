"""Local-only sampling and approximate similarity; no external image search service."""
import hashlib
from io import BytesIO
from pathlib import Path
import math
from PIL import Image, ImageOps, ImageFilter, ImageStat
from collect import fetch, web_url

Image.MAX_IMAGE_PIXELS=45_000_000


def pixel_info(raw, crop=None):
    with Image.open(BytesIO(raw)) as src:
        if src.width*src.height>45_000_000:
            raise ValueError('图像尺寸超限')
        fmt=src.format
        im=ImageOps.exif_transpose(src)
        if crop is not None:
            x,y,r,b=crop
            if not (0<=x<r<=im.width and 0<=y<b<=im.height):
                raise ValueError('取样框越界')
            im=im.crop(crop)
        if 'A' in im.getbands() or 'transparency' in im.info:
            bg=Image.new('RGB',im.size,'white')
            rgba=im.convert('RGBA')
            bg.paste(rgba,mask=rgba.getchannel('A'))
            im=bg
        else:
            im=im.convert('RGB')
        shape=list(im.size)
        im.thumbnail((480,480))
        gray=im.convert('L')
        tiny=gray.resize((9,8))
        sig=''.join('1' if tiny.getpixel((x,y))>tiny.getpixel((x+1,y)) else '0'
                    for y in range(8) for x in range(8))
        edges=gray.filter(ImageFilter.FIND_EDGES)
        if min(edges.size)>6:
            edges=edges.crop((2,2,edges.width-2,edges.height-2))
        grid=list(gray.resize((6,6)).getdata())
        pix=im.quantize(colors=18,method=Image.Quantize.MEDIANCUT)
        palette=pix.getpalette()
        colors=[]
        for n,idx in sorted(pix.getcolors(),reverse=True):
            rgb=palette[idx*3:idx*3+3]
            if not colors or min(math.dist(rgb,p) for p in colors)>=45:
                colors.append(rgb)
            if len(colors)==6:
                break
        if not colors:
            raise ValueError('未取得颜色')
        return {'size':shape,'format':fmt,'sha256':hashlib.sha256(raw).hexdigest(),
                'hash':'%016x'%int(sig,2),'palette':['#%02X%02X%02X'%tuple(c) for c in colors],
                'luma_grid':grid,'edge_grid':list(edges.resize((6,6)).getdata()),
                'contrast':round(ImageStat.Stat(gray).stddev[0],2),
                'detail':round(ImageStat.Stat(edges).mean[0],2)}


def diff(a,b):
    def rgb(h):
        return tuple(bytes.fromhex(h[1:]))
    def nearest(x,y):
        return sum(min(math.dist(rgb(i),rgb(j)) for j in y) for i in x)/len(x)
    def delta(key):
        return sum(abs(x-y) for x,y in zip(a[key],b[key]))/len(a[key])
    x,y=a['palette'],b['palette']
    return (bin(int(a['hash'],16)^int(b['hash'],16)).count('1'),
            (nearest(x,y)+nearest(y,x))/2,delta('luma_grid'),delta('edge_grid'))


def similarity(a,b):
    h,color,layout,edges=diff(a,b)
    return round(100*(.42*math.exp(-color/65)+.33*math.exp(-layout/70)
                     +.15*math.exp(-edges/24)+.1*(1-h/64)),1)


def duplicate(a,b):
    if a['sha256']==b['sha256'] and a.get('crop')==b.get('crop'):
        return '图像相同'
    h,color,layout,edges=diff(a,b)
    if h<=5 and color<=23 and layout<13 and edges<12:
        return '近重复'
    if h<=10 and layout<24:
        return '疑似同版'
    return ''


def read_image(root,loc,refresh=False):
    if web_url(loc):
        f=root/'cache'/hashlib.sha256(loc.encode()).hexdigest()
        if not f.exists() or refresh:
            raw,_=fetch(loc)
            with Image.open(BytesIO(raw)) as im:
                im.verify()
            f.parent.mkdir(exist_ok=True)
            f.write_bytes(raw)
    else:
        f=(root/loc).resolve()
        if root.resolve() not in f.parents or not f.is_file():
            raise ValueError('本地图须在任务目录内')
    if f.stat().st_size>25*1024*1024:
        raise ValueError('图像超过 25 MiB')
    return f.read_bytes(),str(f.relative_to(root.resolve()))
