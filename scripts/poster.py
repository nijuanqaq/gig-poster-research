"""Command-line entry point for the gig-poster-research Codex skill."""
import argparse
from pathlib import Path
from datetime import date
import json
import hashlib
import re
import sys
from urllib.parse import urlsplit
from plan import plan, queries, save_csv
from collect import read_page, web_url, key
from vision import pixel_info, read_image, similarity, duplicate
from publish import publish, FIELDS, validate_editorial


def write(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def read(p,default=None):
    if not p.exists() and default is not None:
        return default
    return json.loads(p.read_text(encoding='utf-8-sig'))


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16]


def init(w,a):
    w.mkdir(parents=True,exist_ok=True)
    if any(w.iterdir()):
        raise ValueError('请选新的空任务目录以保留旧项目')
    b=plan(a.topic,a.count,a.extra,date.today())
    if a.reference:
        raw=Path(a.reference).read_bytes()
        b['reference']=pixel_info(raw,a.crop)
        b['reference']['crop']=a.crop
        print('参考图本地取样',b['reference']['palette'])
    write(w/'brief.json',b)
    save_csv(w/'queries.csv',['渠道','语言','策略','搜索词'],queries(b['terms'],date.fromisoformat(b['as_of'])))
    write(w/'candidates.json',[])
    write(w/'editorial.json',{'summary':'','coverage':'','directions':[],'resources':[]})
    (w/'urls.txt').touch()
    print('目标',b['count'],'近两年起点',b['since'],'词条',len(b['terms']))


def pages(w,a):
    db=read(w/'pages.json',{})
    for line in (w/'urls.txt').read_text(encoding='utf-8-sig').splitlines():
        url=line.strip()
        if not url or url.startswith('#') or (url in db and not a.refresh):
            continue
        try:
            db[url]=dict(read_page(url),checked=date.today().isoformat())
            print(url,len(db[url]['images']),'个图像线索')
        except Exception as e:
            db[url]={'error':str(e)}
            print(url,'未读取',e)
        write(w/'pages.json',db)
    listing=[]
    for n,(u,p) in enumerate(db.items(),1):
        for k,im in enumerate(p.get('images',[]),1):
            listing.append([str(n)+'.'+str(k),p.get('title',''),im['alt'],u,im['image']])
    save_csv(w/'images.csv',['编号','页面标题','图像说明','来源','图像地址'],listing)


def pick(w,a):
    """Resolve page.image indexes from the reviewable contact list."""
    pages=list(read(w/'pages.json').items())
    rows=read(w/'candidates.json')
    ids={x['id'] for x in rows}
    for item in a.choices:
        code,ref=item.split('=',1)
        if code in ids or not re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,31}',code):
            raise ValueError('重复或无效编号 '+code)
        p,n=map(int,ref.split('.'))
        if not (1<=p<=len(pages) and 1<=n<=len(pages[p-1][1].get('images',[]))):
            raise ValueError('图像索引无效 '+ref)
        u,page=pages[p-1]
        rows.append({'id':code,'source':u,'image':page['images'][n-1]['image']})
        ids.add(code)
    write(w/'candidates.json',rows)
    print('候选共',len(rows),'件')


def record():
    return {'verified':False,'checked':'','evidence':'','title':'','publisher':'','designer':'',
            'status':'','published':'','event_date':'','region':'','event':'','style':'','tags':[],
            'series':'','classic_note':'','fit':0,'quality':0,'display':'link','display_basis':'',
            'notes':{k:'' for k in FIELDS}}


def source_ok(u):
    if not web_url(u):
        return False
    p=urlsplit(u)
    return not (re.search(r'\.(png|jpe?g|gif|webp|avif)$',p.path,re.I)
                or re.search(r'^/(search|explore|hashtag|tags?)(/|$)',p.path,re.I)
                or (p.path in ('','/') and not p.query))


def scan(w,a):
    brief=read(w/'brief.json')
    candidates=read(w/'candidates.json')
    reviews=read(w/'review.json',{})
    db=read(w/'pages.json',{})
    items={}
    for c in candidates:
        i=c['id']
        if not re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,31}',i) or i in items:
            raise ValueError('候选编号重复或不合法 '+i)
        entry=items[i]={'input':fingerprint(c)}
        try:
            if not source_ok(c['source']):
                raise ValueError('需要具体的原作页面')
            page=db.get(c['source'],{})
            entry['page_match']=any(x['image']==c['image'] for x in page.get('images',[]))
            raw,fn=read_image(w,c['image'],a.refresh)
            entry.update(pixel_info(raw,c.get('crop')))
            entry['file']=fn
            entry['crop']=c.get('crop')
            short,long=sorted(entry['size'])
            if short<brief['min_short'] or long<brief['min_long']:
                raise ValueError('低分辨率')
            if entry['contrast']<3 or (entry['detail']<0.4 and entry['contrast']<10):
                raise ValueError('空白或信息过少')
            if entry['detail']<5:
                entry['inspect']='低边缘密度，放大检查小字与焦点'
            if 'reference' in brief:
                ref=brief['reference']
                entry['similarity']=similarity(entry,ref)
                if entry['sha256']==ref['sha256'] or duplicate(entry,ref) in ('近重复','图像相同'):
                    raise ValueError('参考图自身或近重复')
                if duplicate(entry,ref)=='疑似同版':
                    entry['inspect']='疑似参考图的其他版本，核实后仅保留独立作品'
            token=fingerprint([c,entry['sha256']])
            if i not in reviews:
                reviews[i]=record()
                reviews[i]['binding']=token
            if reviews[i].get('binding')!=token:
                raise ValueError('图或来源已变，请更换编号并重新审阅')
        except Exception as e:
            entry['reject']=str(e)
        print(i,entry.get('reject') or (str(entry['size'])+' '+str(entry.get('similarity',''))))
    eligible=[i for i in items if 'reject' not in items[i]]
    for idx,i in enumerate(eligible):
        near={j:duplicate(items[i],items[j]) for j in eligible[:idx]}
        items[i]['similar']={k:v for k,v in near.items() if v}
    write(w/'scan.json',items)
    write(w/'review.json',reviews)


def precision(s):
    if not s:
        return None
    if not re.fullmatch(r'\d{4}(-\d\d(-\d\d)?)?',s):
        raise ValueError('日期格式应为 YYYY、YYYY-MM 或 YYYY-MM-DD')
    return date.fromisoformat(s+{4:'-01-01',7:'-01',10:''}[len(s)])


def validate(b,m):
    if m.get('verified') is not True:
        raise ValueError('待核实')
    for k in ('checked','title','publisher','evidence','region','event','style','designer'):
        if not isinstance(m.get(k),str) or not m[k].strip():
            raise ValueError('缺少 '+k)
    if len(m['checked'])!=10 or precision(m['checked'])>date.today():
        raise ValueError('核验日期无效')
    if m['status'] not in ('委托','官方','作者作品','经典档案'):
        raise ValueError('需确认项目性质')
    if not isinstance(m['tags'],list) or not all(isinstance(t,str) for t in m['tags']):
        raise ValueError('tags 需要字符串列表')
    if any(type(m[k])!=int or not b['min_'+k]<=m[k]<=5 for k in ('fit','quality')):
        raise ValueError('题意或质量未达标')
    pub,evt=precision(m['published']),precision(m['event_date'])
    end=date.fromisoformat(b['as_of'])
    start=date.fromisoformat(b['since'])
    if pub and pub>end:
        raise ValueError('发布日期晚于检索日')
    d=pub or evt
    known=m['published'] or m['event_date']
    old=bool(d and known<b['since'][:len(known)])
    if (old or m['status']=='经典档案') and not m.get('classic_note','').strip():
        raise ValueError('经典对照须说明理由')
    if old or m['status']=='经典档案':
        return '经典对照',0
    if pub and start<=pub<=end:
        return '近期发布',12
    if not pub and evt and start<=evt<=end:
        return '近期演出 · 发布日未核',6
    if not pub and evt and evt>end:
        return '预告 · 发布日未核',4
    return '时段待确认',0


def select(w):
    b=read(w/'brief.json')
    items=read(w/'scan.json')
    reviews=read(w/'review.json')
    candidates=read(w/'candidates.json')
    if len(candidates)!=len(items) or any(items.get(c['id'],{}).get('input')!=fingerprint(c) for c in candidates):
        raise ValueError('候选已变，请重新 scan')
    queue,excluded,selected=[],{},[]
    for c in candidates:
        i=c['id']
        s=items[i]
        if 'reject' in s:
            excluded[i]=s['reject']
            continue
        try:
            m=reviews[i]
            if m.get('binding')!=fingerprint([c,s['sha256']]):
                raise ValueError('审阅与图像不匹配')
            if not source_ok(c['source']):
                raise ValueError('无效原作页')
            if m.get('image_link') and (not web_url(m['image_link']) or m['image_link']!=c['image']
                  or re.search(r'(?i)(signature|token|auth|expires|x-amz-|policy=)',m['image_link'])):
                raise ValueError('仅可链接已核对的公开稳定原图')
            period,bonus=validate(b,m)
            if 'reference' in b and not m.get('comparison'):
                raise ValueError('缺少与参考图的对照')
            score=6*m['fit']+5*m['quality']+bonus+{'委托':10,'官方':9,'作者作品':4,'经典档案':0}[m['status']]
            score+=s.get('similarity',0)*.18+min(5,min(s['size'])/300)
            queue.append(dict(m,id=i,source=c['source'],period=period,score=round(score,2)))
        except (KeyError,ValueError,TypeError) as e:
            excluded[i]=str(e)
    queue.sort(key=lambda x:(-x['score'],x['id']))
    authors={}
    while queue:
        def adjusted(x):
            return x['score']-(0 if '未' in x['designer'] else min(8,authors.get(x['designer'],0)*3))
        m=max(queue,key=adjusted)
        queue.remove(m)
        i=m['id']
        reason=''
        for p in selected:
            j=p['id']
            same_page=key(p['source'])==key(m['source'])
            alternate=all(t.get('panel') for t in (p,m)) and m.get('panel')!=p.get('panel')
            sim=duplicate(items[i],items[j])
            if same_page and not alternate:
                reason='同一来源'
            elif m.get('series') and p.get('series')==m['series']:
                reason='同一模板'
            elif sim in ('近重复','图像相同') or (sim and not (m.get('distinct') or p.get('distinct'))):
                reason=sim
            if reason:
                reason+=' → '+j
                break
        if reason or len(selected)>=b['count']:
            excluded[i]=reason or '备选'
            continue
        selected.append(m)
        authors[m['designer']]=authors.get(m['designer'],0)+1
    out={'selected':[x['id'] for x in selected],'excluded':excluded,'missing':b['count']-len(selected)}
    write(w/'shortlist.json',out)
    print(json.dumps(out,ensure_ascii=False))
    return b,items,selected,out


def build(w,a):
    b,items,selected,out=select(w)
    if not selected:
        raise ValueError('无通过审核的作品，不生成空灵感板')
    if out['missing'] and not a.shortfall:
        raise ValueError('数量不足，先补检。仍不足时用 --shortfall 具体原因')
    ed=read(w/'editorial.json')
    validate_editorial(ed,selected)
    for x in selected:
        s=items[x['id']]
        f=(w/s['file']).resolve()
        if w not in f.parents or hashlib.sha256(f.read_bytes()).hexdigest()!=s['sha256']:
            raise ValueError('图像已变，请重新扫描')
        x.update({k:s[k] for k in ('size','palette','similarity','sha256','crop') if k in s})
        if x['display'] not in ('link','embed') or (x['display']=='embed' and not x.get('display_basis','').strip()):
            raise ValueError('嵌图须有可核实的收录依据')
        if x['display']=='embed' and s['format'] not in ('PNG','JPEG','WEBP'):
            raise ValueError('内嵌仅支持 PNG/JPEG/WebP 静态图')
        x.pop('binding',None)
    publish(w,b,items,selected,ed,a.shortfall if out['missing'] else '',Path(a.out).resolve() if a.out else w/'result')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    for step in ['init','pages','pick','scan','shortlist','build']:
        p=sub.add_parser(step)
        p.add_argument('workspace',type=Path)
        if step=='init':
            p.add_argument('--topic',required=True)
            p.add_argument('--count',type=int)
            p.add_argument('--extra',action='append',default=[])
            p.add_argument('--reference',type=Path)
            p.add_argument('--crop',nargs=4,type=int)
        if step in ('pages','scan'):
            p.add_argument('--refresh',action='store_true')
        if step=='pick':
            p.add_argument('choices',nargs='+',metavar='ID=PAGE.IMAGE')
        if step=='build':
            p.add_argument('--out')
            p.add_argument('--shortfall',default='')
    a=parser.parse_args()
    w=a.workspace.resolve()
    if a.action=='shortlist':
        select(w)
    else:
        {'init':init,'pages':pages,'pick':pick,'scan':scan,'build':build}[a.action](w,a)


if __name__=='__main__':
    try:
        main()
    except (ValueError,FileNotFoundError,KeyError,TypeError,OSError) as e:
        sys.exit('未完成 · '+str(e))
