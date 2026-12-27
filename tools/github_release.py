"""Prepare verified, versioned GitHub Releases attachments. This command is entirely offline."""
import argparse
import datetime
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/d) for d in ('tools', 'src', '.build/deps')]
import publish
import update_feed
from release_archives import check_archive
from atlas_data import FILES, digest, update_path
from update_sources import ACTIVE, OFFICIAL_FEED, Package
from updates import ORIGINAL_126, number, verify

DEST = ROOT/'发行包/GitHub'
REPO = OFFICIAL_FEED.removeprefix('github:')
VERSION = publish.VERSION
DOCS = ('使用说明.md', '更新日志.md', '第三方许可.txt')


def check(condition, detail):
    if not condition:
        raise ValueError(detail)


def regular(path):
    check(not path.is_symlink() and not path.is_junction() and path.is_file(), f'不是普通文件 {path}')
    return path


def release_record(version):
    check(re.fullmatch(r'v[1-9]\d{0,2}\.(?:0|[1-9]\d{0,2})(?:\.(?:0|[1-9]\d{0,2}))?', version)
          and number(version) <= number(VERSION), '请选择本地已有的当前版或历史版。')
    meta = json.loads(regular(ROOT/'versions'/(version+'.json')).read_bytes())
    check(meta['version'] == version and meta['entry'] == f'hyrule-{publish.manifest_version(version)}.exe'
          and set(meta['bootstrap']) == set(publish.EXTRAS)
          and set(meta['resources']) == set(FILES), '需要已签名的 hyrule 共享资源发行版。')
    return meta


def checked_zip(meta, delta):
    version = meta['version']
    name = 'hyrule-'+version
    field = 'archive' if delta or meta['package'] == 'full' else 'full_archive'
    path = ROOT/meta[field]
    check(path.parent == ROOT/'发行包' and path.suffix == '.zip'
          and digest(regular(path)) == meta[field+'_sha256'], f'发行包校验失败 {path.name}')
    if number(version)>=(1,2,6):
        build = meta.get('portable_full',meta) if not delta and version=='v1.2.6' else meta
        raw,info = check_archive(path,publish.manifest_version(version),delta,verify,build['bootstrap']['hyrule.exe'],
                                 meta.get('changed',[]),build['changelog_sha256'])
        check(hashlib.sha256(raw).hexdigest()==build['bootstrap'][ACTIVE] and
              info['files']['program']['sha256']==build['sha256'] and
              all(info['files'][k]['sha256']==meta['resources'][k] for k in FILES),
              '签名清单与发行记录不一致。')
        return path,raw,info
    package = Package(path)
    raw = package.manifest()
    info = verify(raw, False)
    files = info['files']
    check(info['version'] == version and info.get('brand') == 'hyrule'
          and files['program']['sha256'] == meta['sha256']
          and all(files[k]['sha256'] == meta['resources'][k] for k in FILES),
          '签名清单与发行记录不一致。')
    folder = '' if delta else name+'/'
    docs = name+'-说明/' if delta else folder
    hashes = {folder+key: sha for key, sha in meta['bootstrap'].items()}
    hashes[folder+meta['entry']] = meta['sha256']
    hashes[docs+'更新日志.md'] = meta['changelog_sha256']
    for key in meta['changed'] if delta else FILES:
        sha = meta['resources'][key]
        relative = update_path(key, sha) if delta else key
        hashes[folder+'data/'+relative] = sha
    allowed = set(hashes) | {docs+doc for doc in DOCS}
    if delta:
        allowed.add(docs+'升级说明.txt')
    check(set(package.names) == allowed, '压缩包中有多余或缺失的文件。')
    with zipfile.ZipFile(path) as z:
        for member, expected in hashes.items():
            with z.open(member) as stream:
                check(hashlib.file_digest(stream, 'sha256').hexdigest() == expected, '校验失败 '+member)
        for member in allowed-set(hashes):
            check(0 < package.names[member] < 2_000_000, '说明文件大小异常。')
            z.read(member).decode('utf-8-sig')
    return path, raw, info


def release_notes(info, archives, base, online):
    version = info['version']
    links = f'https://github.com/{REPO}/releases'
    lines = ['## Windows x64', '', '完整解压后启动 **hyrule.exe**。运行需要 Microsoft Edge WebView2。', '']
    for name in archives:
        caption = ('离线增量包 · 仅供导入，请在「设置 → 关于与更新」中选择原 ZIP，无需解压'
                   if name.endswith('-update.zip') else '下载完整包 · 解压后双击 hyrule.exe')
        lines.append(f'- [{caption}]({links}/download/{version}/{name})')
    lines += [f'- [全部历史版本]({links})', '']
    if version == 'v1.2.2':
        lines += ['早期同为 v1.2.2 的构建请将完整包解压到新目录一次，原有用户设置和记录会保留。', '']
    if number(version)>=(1,2,7):
        lines += ['请保留与 `hyrule.exe` 同级的 `data` 文件夹。旧版可在「关于与更新」中导出便携版。', '']
    if version == 'v1.2.6':
        lines += ['**同级 data 目录修订**　请将完整 ZIP 解压到新的可写文件夹，双击 `hyrule.exe`。'
                  '地图保存在旁边的 `data`，程序和更新放在 `data/.hyrule`。早期 v1.2.6 用户请重新下载完整包。'
                  '原在线更新和离线增量包保留旧版兼容性，不会更改原启动器的路径。个人记录继续沿用。', '']
    if online:
        lines += ['在「设置 → 关于与更新」中可检查更新。客户端会自动读取 latest.json 和 .bin，无需手动下载这些附件。', '']
    lines += ['## 本版变化', '', *['- '+line for line in info['notes']], '', '## SHA-256', '']
    lines += [f'- {name}  {sha}' for name, sha in archives.items()]
    return '\n'.join(lines)+'\n'


def file_hashes(folder):
    check(not folder.is_symlink() and not folder.is_junction() and folder.is_dir(), '发布目录无效。')
    return {p.name: digest(regular(p)) for p in sorted(folder.iterdir())}


def verify_folder(folder, expected, notes):
    check(not folder.is_symlink() and not folder.is_junction()
          and {p.name for p in folder.iterdir()} == {'assets', 'Release.md'}, '目录中含有其他文件，拒绝覆盖。')
    check(file_hashes(folder/'assets') == expected, '发布附件不匹配，请检查目录。不会覆盖已有版本。')
    check(regular(folder/'Release.md').read_bytes() == notes.encode(), '发布说明不匹配，未覆盖已有文件。')


def prepare(version, destination=DEST):
    meta = release_record(version)
    full, raw, info = checked_zip(meta, False)
    full_info = info
    archives = {f'hyrule-{version}.zip': full}
    if meta['package'] == 'update':
        delta, signed, delta_info = checked_zip(meta, True)
        if version=='v1.2.6' and 'portable_full' in meta:
            # Preserve the exact published updater for already installed v1.2.6 clients.
            check(hashlib.sha256(signed).hexdigest()==ORIGINAL_126 and
                  all(delta_info['files'][k]==info['files'][k] for k in FILES),
                  '原版 v1.2.6 在线更新清单或资源与发行记录不符。')
            raw,info = signed,delta_info
        else:
            check(signed == raw, '增量包与完整包使用了不同的签名清单。')
        base = publish.choose_base(meta['update_from'])
        check(base and base['archive_sha256'] == meta['base_archive_sha256']
              and sorted(publish.package_paths(meta['resources'], base)) == meta['changed'], '增量包基础版本不匹配。')
        archives[f'hyrule-{version}-update.zip'] = delta
    sums = {name: digest(path) for name, path in archives.items()}
    folder = destination/version
    latest = version == VERSION
    # Existing releases keep their full set of assets after a later VERSION is built.
    online = latest or (folder/'assets/latest.json').is_file()
    notes = release_notes(dict(full_info,version=version), sums, meta.get('update_from'), online)
    if online:
        sums['latest.json'] = hashlib.sha256(raw).hexdigest()
        sums.update({f['sha256']+'.bin': f['sha256'] for f in info['files'].values()})
    if latest:
        verify(raw, True)
        active, objects = update_feed.index(ROOT)
        check(active == raw and (number(version)>=(1,2,6) or digest(regular(ROOT/publish.ENTRY)) == meta['bootstrap'][publish.ENTRY]),
              '本机启动器或签名清单与当前完整包不符。')
        expiry = datetime.datetime.fromtimestamp(info['expires'], datetime.timezone.utc)
        print('在线更新清单有效期至', expiry.isoformat())
        if info['expires'] - time.time() < 30*86400:
            print('注意，清单有效期不足 30 天，请及时安排下一版。')
    destination.mkdir(parents=True, exist_ok=True)
    check(not destination.is_symlink() and not destination.is_junction(), '发布目录不能是链接。')
    if folder.exists():
        verify_folder(folder, sums, notes)
    else:
        with tempfile.TemporaryDirectory(dir=destination, prefix='prepare-') as tmp:
            work = Path(tmp)/version
            assets = work/'assets'
            if latest:
                update_feed.export(raw, objects, assets, github=True)
            else:
                assets.mkdir(parents=True)
            for name, path in archives.items():
                publish.copy_checked(path, assets/name)
            (work/'Release.md').write_bytes(notes.encode())
            verify_folder(work, sums, notes)
            work.rename(folder)
    print(version, '当前正式版' if latest else '历史版', len(sums), '个附件', folder)
    return folder


def build_if_new():
    # Same-version preparation must never re-sign or replace an existing build.
    if publish.manifest.exists():
        return
    publish.choose_base('v1.0')
    history = (ROOT/'docs/client/更新日志.md').read_text('utf8').splitlines()
    check(len(history) > 2 and history[2].strip() == '## '+VERSION, '请先在更新日志顶部记录新版本。')
    check((ROOT/'.build/deps/PyInstaller').is_dir(), '请先安装本地构建依赖。')
    subprocess.run([sys.executable, '-S', '-B', '-X', 'utf8', ROOT/'tools/build.py'],
                   check=True, cwd=ROOT, creationflags=subprocess.CREATE_NO_WINDOW)
    publish.publish(update_from='v1.0', with_full=True)


def main():
    parser = argparse.ArgumentParser(description='仅生成和验证本地 GitHub Releases 附件，不联网。')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--version', default=VERSION, help='指定已有发行记录的版本')
    mode.add_argument('--build-if-new', action='store_true', help='仅当 VERSION 是新版本时构建完整包与增量包')
    args = parser.parse_args()
    if args.build_if_new:
        build_if_new()
    import clr
    clr.AddReference(str(ROOT/'.build/AtlasWindow.dll'))
    prepare(args.version)
    print('本地准备完成，未上传。仓库', REPO)


if __name__ == '__main__':
    main()
