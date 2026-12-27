"""Read only the installed game. Intermediate tables stay in the ignored build directory."""
import sys,json,struct,os,re
from pathlib import Path
ROOT=Path.cwd()
sys.path.insert(0,str(ROOT.parent/'Master Cycle Zero/tools'))
from byml_io import parse_byml
import zstandard as zs
g=Path(sys.argv[1]) if len(sys.argv)>1 else Path(os.environ['TOTK_GAME'])
idx={e['path']:e for e in json.loads((g/'romfs/index.json').read_bytes())['files']}
f=(g/'romfs/romfs.bin').open('rb')
def raw(k):
 e=idx[k];f.seek(e['offset']);return f.read(e['size'])
def arc(b):
 o=struct.unpack_from('<I',b,12)[0];n=struct.unpack_from('<H',b,26)[0]
 for _,k,a,c in struct.iter_unpack('<IIII',b[32:32+16*n]):
  start=40+n*16+(k&0xffffff)*4
  yield b[start:b.index(b'\0',start)].decode(),b[o+a:o+c]
ds={d.dict_id():zs.ZstdDecompressor(dict_data=d) for _,v in arc(zs.ZstdDecompressor().decompress(raw('Pack/ZsDic.pack.zs'))) for d in [zs.ZstdCompressionDict(v)]}
ds[0]=zs.ZstdDecompressor()
def dec(b):return ds[zs.get_frame_parameters(b).dict_id].decompress(b)
def read(k):return parse_byml(dec(raw(k)))[2]
def paths(s):return [k for k in idx if s.lower() in k.lower()]

WORK=ROOT/'.build'/'scene'
WORK.mkdir(exist_ok=True)
def dump(file,val): file.write_text(json.dumps(val,ensure_ascii=False,separators=(',',':')),'utf8')
def load(file):return json.loads(file.read_text('utf8'))
def scan():
 from msbt_io import parse_msbt
 texts={}
 for k,v in arc(dec(raw(paths('Mals/CNzh')[0]))):
  if k.startswith(('ActorMsg/','LocationMsg/','StaticMsg/DragonMemory.')) and k.endswith('.msbt'):
   table=parse_msbt(v)
   texts[k]={name:table['texts_raw'][i].decode('utf-16-le',errors='ignore').strip('\0') for i,name in table['labels'].items()}
 dump(WORK/'cn.json',texts)
 extras()
 print('tables',len(texts),flush=True)
 gamedata=read(paths('GameData/GameDataList')[0])
 print(gamedata.keys(),flush=True)
 dump(WORK/'gamedata.json',gamedata)
 paths0=[k for k in idx if k.startswith('Banc/') and '/Merged/' not in k and k.endswith(('_Dynamic.bcett.byml.zs','_Static.bcett.byml.zs'))]
 with (WORK/'actors.txt').open('w',encoding='utf8') as out,(WORK/'ai.txt').open('w',encoding='utf8') as logic:
  for i,p in enumerate(paths0):
   if i%400==0:print(i,len(paths0),p,flush=True)
   d=read(p)
   for a in d.get('Actors',[]):
    row=[p[5:-14],a.get('Gyaml'),a.get('Hash'),a.get('Translate'),a.get('Dynamic',{})]
    out.write(json.dumps(row,separators=(',',':'))+'\n')
   for a in d.get('AiGroups',[]):
    logic.write(json.dumps([p[5:-14],a],separators=(',',':'))+'\n')
def extras():
 for key in ('MainField','MinusField'):
  dump(WORK/(key+'.json'),read(paths('Banc/'+key+'/LocationArea/')[0]))
  dump(WORK/(key+'Box.json'),read(paths('Banc/'+key+'/RecycleBox/')[0]))
 dump(WORK/'hidden.json',read(paths('MainField.hiddenkorok')[0]))
def aliases():
 names={name[:-5] for k,table in load(WORK/'cn.json').items() if k.startswith('ActorMsg/') for name in table if name.endswith('_Name')}
 with (WORK/'actors.txt').open(encoding='utf8') as source:
  actors={json.loads(row)[1] for row in source if re.search(r'","(?:Npc_|Animal_|Item_)',row)}
 aliases={}
 for key in sorted(actors-names):
  path='Pack/Actor/'+key+'.pack.zs'
  if path not in idx:continue
  actor='Actor/'+key+'.engine__actor__ActorParam.bgyml'
  node=next((parse_byml(v)[2] for k,v in arc(dec(raw(path))) if k==actor),{})
  label=node.get('Components',{}).get('ActorNameRef','').split('/')[-1].split('.')[0]
  if label in names:aliases[key]=label
 dump(WORK/'aliases.json',aliases)
if __name__=='__main__':
 scan()
 aliases()
