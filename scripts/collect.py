"""Read public project pages and image data. Never execute page scripts or use account cookies."""
from html.parser import HTMLParser
from html import unescape
from urllib.parse import urlsplit, urljoin, urlunsplit, parse_qsl, urlencode
import ipaddress
import socket
import time
import re
import requests

LAST = {}


def web_url(u):
    try:
        p = urlsplit(u)
        host = (p.hostname or '').lower().rstrip('.')
        return (p.scheme in ('https', 'http') and '.' in host and not p.username and not p.password
                and not re.search(r'[\s\\<>"\x00-\x1f]', u)
                and not host.endswith(('.invalid', '.test', '.localhost', '.local', '.example'))
                and not re.search(r'(^|\.)example\.(com|net|org)$', host)
                and p.port in (None, 80, 443))
    except (TypeError, ValueError, AttributeError):
        return False


def key(u):
    p = urlsplit(u)
    q = [(k,v) for k,v in parse_qsl(p.query,keep_blank_values=True)
         if not k.lower().startswith('utm_') and k.lower() not in ('gclid','fbclid','igshid','igsh')]
    return urlunsplit(('',re.sub(r'^www\.','',p.netloc.lower()),p.path.rstrip('/'),urlencode(sorted(q)),''))


def fetch(url, page=False):
    limit = (5 if page else 25) * 1024 * 1024
    for _ in range(5):
        if not web_url(url):
            raise ValueError('非公开 HTTP(S) 地址')
        p = urlsplit(url)
        ips = socket.getaddrinfo(p.hostname, p.port or 443, type=socket.SOCK_STREAM)
        def public(address):
            ip=ipaddress.ip_address(address)
            if ip.is_global and not ip.is_multicast:
                return True
            # Some desktop DNS proxies map every public domain to RFC 2544 space.
            return (p.scheme=='https' and (ip in ipaddress.ip_network('198.18.0.0/15')
                    or ip in ipaddress.ip_network('2001:2::/48'))
                    and not re.fullmatch(r'[0-9.]+',p.hostname)
                    and re.fullmatch(r'[a-z]{2,}',p.hostname.split('.')[-1]))
        if not ips or any(not public(i[4][0]) for i in ips):
            raise ValueError('跳过非公网地址')
        time.sleep(max(0, LAST.get(p.hostname, 0)+1.1-time.monotonic()))
        LAST[p.hostname] = time.monotonic()
        with requests.get(url,headers={'User-Agent':'GigPosterResearch/1.0 (public portfolio research)',
                          'Accept':'text/html,application/xhtml+xml' if page else 'image/jpeg,image/png,image/webp,image/*'},
                          allow_redirects=False,timeout=(6,18),stream=True) as r:
            if r.is_redirect:
                url = urljoin(url,r.headers['Location'])
                continue
            r.raise_for_status()
            ct = r.headers.get('Content-Type','').split(';')[0].lower()
            if page and ct not in ('text/html','application/xhtml+xml'):
                raise ValueError('需要作品页')
            if not page and not ct.startswith('image/'):
                raise ValueError('不是图片')
            buf=bytearray()
            for block in r.iter_content(65536):
                buf.extend(block)
                if len(buf)>limit:
                    raise ValueError('内容超限')
            if page:
                enc = requests.utils.get_encoding_from_headers(r.headers)
                if not enc or enc.lower()=='iso-8859-1':
                    m = re.search(br'charset=["\x27]?([\w-]+)',buf[:8192],re.I)
                    enc = m[1].decode('ascii') if m else 'utf-8'
                return buf.decode(enc,'replace'),r.url
            return bytes(buf),r.url
    raise ValueError('重定向过多')


class Gallery(HTMLParser):
    def __init__(self,base):
        super().__init__()
        self.base,self.title,self.images,self.anchors,self.active = base,'',{},{},False

    def add(self,url,label):
        if not url:
            return
        u=urljoin(self.base,unescape(url.strip()))
        if web_url(u) and not re.search(r'\.svg(\?|$)|/avatars?/|/favicon|/icon[_-]|facebook\.com/tr\?|default_avatar',u,re.I):
            if len(self.images)<70:
                self.images.setdefault(u,label[:160])

    def handle_starttag(self,tag,attrs):
        a={k:v or '' for k,v in attrs}
        if tag=='title':
            self.active=True
        elif tag=='meta' and (a.get('property') or a.get('name')) in ('og:image','twitter:image','og:image:url'):
            self.add(a.get('content'),'分享图 · 核实是否为正稿')
        elif tag in ('img','source'):
            alt = a.get('alt','')
            for field in ['data-src','data-original','src']:
                self.add(a.get(field),alt)
            for part in a.get('data-srcset',a.get('srcset','')).split(',')[-1:]:
                if part.strip():
                    self.add(part.split()[0],alt)
        elif tag=='a' and a.get('href'):
            u=urljoin(self.base,a['href'])
            if web_url(u) and urlsplit(u).hostname==urlsplit(self.base).hostname and len(self.anchors)<90:
                self.anchors[u]=None

    def handle_data(self,data):
        if self.active:
            self.title += data

    def handle_endtag(self,tag):
        if tag=='title':
            self.active=False


def read_page(url):
    raw,final=fetch(url,True)
    g=Gallery(final)
    g.feed(raw)
    return {'url':final,'title':' '.join(g.title.split())[:240],
            'images':[{'image':k,'alt':v} for k,v in g.images.items()],
            'links':list(g.anchors)}
