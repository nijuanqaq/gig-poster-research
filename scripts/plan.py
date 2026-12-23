"""Multilingual search planner. Each row is a search instruction, never a citation."""
from pathlib import Path
from datetime import date
import csv
import re
import unicodedata

BASE=Path(__file__).resolve().parents[1]
GROUPS='演出 风格 配色 构图 字体 图形 质感 地域 溯源'.split()
SITES=[
 ('日本设计师','foriio.com',1),('日本演出','livepocket.jp',1),('日本主办','tiget.net',1),
 ('日本官网','jp',1),('X','x.com',1),('Instagram','instagram.com',1),
 ('Behance','behance.net',2),('Dribbble','dribbble.com',2),
 ('Pinterest','pinterest.com',2),('Designspiration','designspiration.com',2),
 ('站酷','zcool.com.cn',0),('古田路9号','gtn9.com',0),
 ('日本设计媒体','jagda.or.jp',1),('字体案例','fontsinuse.com',2),
 ('海报档案','posterhouse.org',2)]
RELATED={
 '千禧复古':'十字星芒 立体字 界面窗口 铬金属', '赛博':'扫描线 色差偏移 窄体大写',
 '水感拟物':'透明玻璃 水泡 渐变网格', '日系亚文化':'拼贴 像素字 复印噪点',
 '地雷系':'缎带蕾丝 明朝体 中轴对称','量产型':'缎带蕾丝 圆体 粉彩',
 '哥特':'哥特花体 荆棘玫瑰 中轴对称','视觉系':'明朝体 复印噪点 对角线',
 '朋克':'破纸边缘 拼贴 复印噪点','日系二次元':'手绘插画 圆体 网点',
 '电波系':'像素字 界面窗口 霓虹','瑞士国际主义':'非对称网格 黑体 双色套印',
 '极简主义':'大留白 非对称网格 黑体','粗粝做旧':'网点 复印噪点 破纸边缘',
 '实验性排版':'满版文字 色差偏移 竖排','解构主义':'拼贴 对角线 窄体大写',
 '3D 抽象':'透明玻璃 高光反射 立体字','液态金属':'铬金属 高光反射 立体字',
 '未来主义':'渐变网格 银色 窄体大写','蓝白':'冰蓝 透明玻璃','黑红':'双色套印 网点',
 '拼盘演出':'人物矩阵 多舞台分栏 窄体大写','地下偶像':'中心人像 手写字',
 '生诞祭':'中心人像 手写字','音乐节':'多舞台分栏 人物矩阵','电子音乐':'渐变网格 满版文字',
 '视觉系演出':'视觉系 哥特花体','DJ 派对':'实验性排版 扫描线'}
def cutoff(d):
    try:
        return d.replace(year=d.year-2)
    except ValueError:
        return d.replace(year=d.year-2,day=28)


def norm(x):
    return re.sub(r'\s+','',unicodedata.normalize('NFKC',x).lower())


def match(topic,extra):
    rows=[]
    raw=(BASE/'references/lexicon.tsv').read_text(encoding='utf-8-sig')
    q=norm(topic)
    for line in raw.splitlines()[1:]:
        g,z,j,e,a=line.split('\t')
        terms=[z,j,e]+a.split(',')
        hit=any(norm(w) in q for w in terms if w)
        rows.append([g,z,j,e,'命中' if hit else ''])
    for s in extra:
        values=[x.strip() for x in s.split('|')]
        if len(values)!=4 or not all(values) or values[0] not in GROUPS:
            raise ValueError('--extra 格式为 分组|中文|日文|英文')
        rows=[r for r in rows if r[:2]!=values[:2]]
        rows.insert(0,values+['补充'])
    direct={x[1] for x in rows if x[4]}
    if len({r[1] for r in rows if r[0]=='演出' and r[4]}-{'演出海报'})>0:
        for r in rows:
            if r[1]=='演出海报' or (r[1]=='偶像演出' and '地下偶像' in direct):
                r[4]=''
    related={v for w in direct for v in RELATED.get(w,'').split()}
    for r in rows:
        if not r[4] and (r[1] in related or r[0]=='溯源'):
            r[4]='扩展'
    for g,z in [('演出','演出海报'),('构图','非对称网格'),('字体','黑体'),('质感','纸张纤维')]:
        if not any(r[4] and r[0]==g for r in rows):
            next(x for x in rows if x[1]==z)[4]='扩展'
    return [r for r in rows if r[4]]


def queries(words,asof):
    entries=[]
    def add(site,lang,mode,query):
        parts=list(dict.fromkeys(t for t in query if t))
        query=' '.join(t for t in parts if not any(
            len(t)<len(other) and t.casefold() in other.casefold()
            for other in parts if not other.startswith(('site:','after:'))))
        if query and not any(e[3]==query for e in entries):
            entries.append([site,['中文','日本語','English'][lang],mode,query])
    def terms(group,lang,direct=False):
        return [('Y2K 千禧复古' if lang==0 and w[1]=='千禧复古' else w[lang+1])
                for w in words if w[0]==group and (not direct or w[4]!='扩展')]
    def build(i):
        event=terms('演出',i,True) or terms('演出',i)
        style=terms('风格',i,True)
        region=terms('地域',i,True)
        color=terms('配色',i,True)
        form=['海报','フライヤー','poster'][i]
        core=event[:2]+[form]+style[:1]+color[:1]
        return event,region,core,form
    for i in range(3):
        event,region,core,form=build(i)
        add('公开检索',i,'精确',region+core)
        add('公开检索',i,'近两年线索',core+['after:'+cutoff(asof).isoformat()])
        add('公开检索',i,'追溯',event[:2]+[form,['设计 案例','デザイン 担当','design credits'][i]])
        for field in ('演出','风格','配色','构图','字体','图形','质感'):
            for word in terms(field,i)[:6]:
                add('公开检索',i,field,([word,form]+terms('风格',i,True)[:1] if field=='演出'
                                      else event[:1]+[form,word]+(terms('风格',i,True)[:1] if field!='风格' else [])))
        add('公开检索',i,'经典对照',event[:1]+[form,['设计档案','アーカイブ','design archive'][i]])
    for label,domain,i in SITES:
        event,region,core,form=build(i)
        add(label,i,'定向',['site:'+domain]+core)
        add(label,i,'放宽',['site:'+domain]+event[:1]+[['主视觉','告知','flyer'][i]])
    return entries


def save_csv(path,header,rows):
    def safe(s):
        return "'"+s if isinstance(s,str) and s.lstrip().startswith(('=','+','-','@')) else s
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(header)
        for row in rows:
            writer.writerow([safe(x) for x in row])


def plan(topic,count,extra,asof):
    m=re.search(r'(\d{1,3})\s*(张|件|幅|款|枚|posters?)',topic,re.I)
    count=count if count is not None else (int(m[1]) if m else 24)
    if count<=0 or not topic.strip():
        raise ValueError('请给出有效的主题和正整数数量')
    return {'topic':topic,'count':count,'as_of':asof.isoformat(),'since':cutoff(asof).isoformat(),
            'min_short':600,'min_long':900,'min_fit':4,'min_quality':4,
            'terms':match(topic,extra)}
