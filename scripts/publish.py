"""Validate the design review and publish portable HTML, Markdown and CSV."""
from datetime import date
import base64
import json
import re
from urllib.parse import quote
from plan import BASE,save_csv
from collect import web_url

FIELDS={'position':'风格与定位','flow':'构图与动线','hierarchy':'版式与信息层级',
        'type':'中日韩英文字体','color':'色彩关系','motifs':'图形与背景','finish':'纹理与光影',
        'ps':'Photoshop','ai':'Illustrator','blender':'Blender','search':'二次检索','transfer':'借鉴与创新'}
IDEAS={'concept':'核心概念','layout':'构图与信息','type':'字体组合','palette':'配色','process':'制作路径','difference':'差异与风险'}
RIGHTS='仅作设计参考。原图、人物肖像、标志与字形的使用权须分别核实。'
COLOR=re.compile(r'#[0-9a-fA-F]{6}$')


def required(obj,keys,label):
    for k in keys:
        if not isinstance(obj.get(k),str) or not obj[k].strip():
            raise ValueError(label+' 缺少 '+k)


def validate_editorial(ed,selected):
    required(ed,['summary','coverage'],'editorial.json')
    if not 3<=len(ed['directions'])<=5:
        raise ValueError('需给出 3–5 套原创方向')
    for d in ed['directions']:
        required(d,['name']+list(IDEAS),'原创方向')
        if not re.search(r'#[0-9a-fA-F]{6}',d['palette']):
            raise ValueError('方向配色请注明 HEX')
    if len({d['name'] for d in ed['directions']})!=len(ed['directions']):
        raise ValueError('原创方向重名')
    if not {'素材','字体'}.issubset(r.get('kind') for r in ed['resources']):
        raise ValueError('需同时推荐素材和字体')
    for r in ed['resources']:
        required(r,['kind','name','url','use','rights','terms'],'资源')
        if not web_url(r['url']) or r['rights'] not in ('待核验','按许可商用','仅参考'):
            raise ValueError('资源 URL 或权利状态不合法')
        if r['rights']=='按许可商用' or r.get('license_url'):
            required(r,['license_url','checked'],'许可')
            if not web_url(r['license_url']) or date.fromisoformat(r['checked'])>date.today():
                raise ValueError('许可链接或日期无效')
    for m in selected:
        required(m['notes'],FIELDS,m['id'])
        layout=m.get('layout',[])
        if m['display']=='link' and not layout:
            raise ValueError(m['id']+' 仅链接时需附版式示意 layout')
        for block in layout:
            x,y,w,h,t,color,kind=block
            if not (0<=x<x+w<=100 and 0<=y<y+h<=100 and isinstance(t,str)
                    and COLOR.fullmatch(color) and kind in ['box','oval','line','type']):
                raise ValueError(m['id']+' 示意块参数有误')


def md(s):
    return re.sub(r'([\\\[\]<>*_\x60])',r'\\\1',str(s)).replace('\n',' ')


def link(title,url):
    return '['+md(title)+'](<'+url+'>)'


def publish(w,b,scans,works,ed,reason,out):
    if out.exists() and any(out.iterdir()):
        raise ValueError('请使用新的空输出目录，避免混入旧版本')
    terms=b['terms']
    if not all(len(t)==5 and all(isinstance(v,str) and v for v in t) for t in terms):
        raise ValueError('请检查词库，每行五列不可为空')
    out.mkdir(parents=True,exist_ok=True)
    save_csv(out/'keywords.csv',['类别','中文','日本語','English','用途'],terms)
    rows=[]
    cat={}
    lines=['# '+md(b['topic']),'',md(ed['summary']),'',
           '检索日 '+b['as_of']+'　·　目标 '+str(b['count'])+'　·　入选 '+str(len(works)),
           '',md(ed['coverage']),'',RIGHTS,
           '','色值由实际图像或标出的正稿区域抽样，按 RGB 近似，非印刷标准色。制作方法为可行路径，原作者说明另行标注。','']
    if reason:
        lines.extend(['数量缺口　'+md(reason),''])
    for m in works:
        i=m['id']
        m['rights']=RIGHTS
        cat.setdefault(m['style'],[]).append(m)
        rows.append([i,m['title'],m['style'],' / '.join(m['tags']),m['event'],m['region'],m['designer'],
                     m['publisher'],m['source'],m['checked'],m['status'],m['published'],m['event_date'],
                     m['period'],'×'.join(map(str,m['size'])),' '.join(m['palette']),m['evidence'],
                     m.get('panel',''),m['display'],m['display_basis'],RIGHTS])
        lines.extend(['## '+i+'　'+link(m['title'],m['source']),'',
                      ' / '.join(md(m[k]) for k in ['region','event','style','period','status']),'',
                      '设计　'+md(m['designer'])+'　·　发布　'+md(m['publisher'])+'　·　核验　'+m['checked'],'',
                      '发布日　'+(m['published'] or '未核实')+'　·　演出日　'+(m['event_date'] or '未核实'),'',
                      '核验依据　'+md(m['evidence'])+' '+md(m.get('panel','')),'',
                      '取样　'+' '.join(m['palette'])+'　·　'+' × '.join(map(str,m['size']))+' px',''])
        for k,t in [('classic_note','经典价值'),('comparison','参考图对照')]:
            if m.get(k):
                lines.extend([t+'　'+md(m[k]),''])
        for k,lab in FIELDS.items():
            lines.extend(['**'+lab+'**　'+md(m['notes'][k]),''])
    save_csv(out/'sources.csv',['编号','标题','主风格','标签','演出','地区','设计师','发布者','原作页','核验日','性质',
              '发布日期','演出日期','时段','取样像素','近似 HEX','核验依据','页内定位','展示方式','展示依据','权利说明'],rows)
    lines.extend(['## 原创设计方向',''])
    for d in ed['directions']:
        lines.extend(['### '+md(d['name']),''])
        lines.extend(['- **'+lab+'**　'+md(d[k]) for k,lab in IDEAS.items()]+[''])
    lines.extend(['## 素材与字体',''])
    for r in ed['resources']:
        lines.extend(['- '+r['kind']+' · '+link(r['name'],r['url'])+'　'+md(r['use'])+'　'+r['rights']+'，'+md(r['terms'])
                      + ('　'+link('许可',r['license_url'])+'　'+r['checked'] if r.get('license_url') else '')])
    (out/'analysis.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    groups=['# 风格索引','',RIGHTS,'']
    for style,ms in cat.items():
        groups.extend(['## '+link(style,'moodboard.html#style='+quote(style)),''])
        for m in ms:
            groups.extend(['- '+m['id']+'　'+link(m['title'],m['source'])+'　'+md(m['designer'])+'　'+' '.join(m['palette'])])
        groups.append('')
    (out/'collections.md').write_text('\n'.join(groups),encoding='utf-8')
    data={'brief':{k:b[k] for k in ('topic','count','since','as_of','terms')},'works':works,
          'editorial':ed,'fields':FIELDS,'ideas':IDEAS,'shortfall':reason,'rights':RIGHTS}
    (out/'catalog.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    for m in works:
        if m['display']=='embed':
            s=scans[m['id']]
            raw=(w/s['file']).read_bytes()
            m['media']='data:image/'+s['format'].lower()+';base64,'+base64.b64encode(raw).decode('ascii')
    template=(BASE/'assets/board.html').read_text(encoding='utf-8')
    encoded=json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    (out/'moodboard.html').write_text(template.replace('__CATALOG__',encoded),encoding='utf-8')
    print(out,'·',len(works),'件 ·',len(cat),'类 ·',sum('media' in m for m in works),'件内嵌')
