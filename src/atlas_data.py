"""Shared, read-only runtime data. Each Windows build carries its own file list."""
import hashlib
import re

FILES=('images.zip','items.json','land.json','lookup.json','wardrobe.json',
       'workshop.json','world.json','world_state.json')+tuple(
    f'hd/{layer}-{i}.zip' for layer in ('ground','sky','depths') for i in range(5))


class DataError(Exception):
    pass


def manifest_version(version):
    """Old launchers require two fields when the patch is zero."""
    return version[:-2] if version.count('.') == 2 and version.endswith('.0') else version


def document(root,name):
    # Development docs live in docs/client. The installed application bundles them at the root.
    path=root/'docs/client'/name
    return path if path.is_file() else root/name


def digest(file):
    with file.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def inventory(folder):
    return {key:digest(folder/key) for key in FILES}


# The original atlas exported ArmorOfLambda_01, _04 and _07 as map labels.
# These quest hints share a category with actual landmarks. The signed legacy
# data retains the source names, but not the message IDs.
_OUTFIT_HINTS={'全身充满力量服','快速攀登山崖服','电击抗性增强服'}


def map_landmarks(rows):
    """Select geographic labels before translation, without changing shared files."""
    return [row for row in rows if not (
        row[2]=='ground' and row[5]=='SpotSmallOther' and row[3] in _OUTFIT_HINTS)]


def update_path(key,sha):
    # An update never overwrites a file referenced by a different client version.
    if key not in FILES or not re.fullmatch('[0-9a-f]{64}',sha):
        raise ValueError('数据文件名或校验值无效。')
    return 'updates/'+sha+'/'+key


def data_folder(home):
    # Keep the top-level map files next to the launcher in data/, while the
    # actual client, manifests, updater and rollback are private to data/.hyrule.
    if home.name.lower()=='.hyrule' and home.parent.name.lower()=='data':
        return home.parent
    # A local build can be tested directly. No working-directory or broad parent search.
    if (home.name=='out' and home.parent.name=='.build' and not (home/'data').exists()
            and (home.parents[1]/'tools/build.py').is_file()):
        return home.parents[1]/'data'
    return home/'data'


def resolve_files(folder,expected):
    if set(expected)!=set(FILES):
        raise DataError('程序的数据清单不完整，请重新解压完整发行包。')
    paths={}
    problems=[]
    for key in FILES:
        sha=expected[key]
        issue='缺少'
        for candidate in (folder/update_path(key,sha),folder/key):
            try:
                if not candidate.is_file():
                    continue
                if digest(candidate)==sha:
                    paths[key]=candidate
                    break
                issue='版本不符或损坏'
            except OSError:
                issue='无法读取'
        else:
            problems.append(key+'（'+issue+'）')
    if problems:
        details='\n'.join(problems[:4])
        if len(problems)>4:
            details+=f'\n共 {len(problems)} 个文件需要恢复。'
        raise DataError('地图数据不完整。请将对应版本的完整 ZIP 解压到新文件夹，'
                        '运行 hyrule.exe 后，data 文件夹应与它在同一目录。离线增量包仅供已安装的客户端导入。'
                        f'\n\n数据目录\n{folder}\n\n{details}')
    return paths
