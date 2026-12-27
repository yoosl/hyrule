"""One-time import from the previous offline atlas. Not required for builds."""
import argparse
import base64
import json
from pathlib import Path
import zipfile

def convert(source, out):
    html = source.read_text(encoding="utf-8")
    def section(name):
        return json.loads(html.split('id="'+name+'">',1)[1].split('</script>',1)[0])
    entries = section("dataset")
    tiles = section("tiles")
    assert len(entries)==333 and len(tiles)==5650
    out.mkdir(parents=True,exist_ok=True)
    def dump(key,obj):
        with (out/(key+".json")).open("x",encoding="utf8",newline="\n") as f:
            json.dump(obj,f,indent=2,ensure_ascii=False)
            f.write("\n")
    with zipfile.ZipFile(out/"images.zip","x") as images:
        def add(key,encoded):
            data=base64.b64decode(encoded,validate=True)
            if data[:4]==b'RIFF' and data[8:12]==b'WEBP':
                ext='.webp'
            elif data.startswith(b'\x89PNG\r\n\x1a\n'):
                ext='.png'
            else:
                raise ValueError(key)
            name=key+ext
            images.writestr(zipfile.ZipInfo(name),data)
            return '/image/'+name
        for a in entries:
            a['image']=add('gear/'+a['id'],a['image'])
            if a.get('base'):
                a['base']['image']=add('base/'+a['id'],a['base']['image'])
        for key,data in tiles.items():
            add('tiles/'+key,data)
        print('服装图标及地图切片',len(images.namelist()))
    dump("items",entries)
    dump("lookup",section("lookup"))
    dump("land",section("land"))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("html",type=Path)
    p.add_argument("empty_directory",type=Path)
    args=p.parse_args()
    convert(args.html,args.empty_directory)
