"""Plan a main-branch candidate and export strictly allowlisted unsigned files."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'.build'
sys.path[:0]=[str(ROOT/x) for x in ('tools','src','.build/deps')]
from ci_policy import (BASELINE, INITIAL, REPO, SHA, VERSION, FILES, advance, artifact_name,
                       merged, require, title, version)
from atlas_data import digest, inventory


def command(*args):
    return subprocess.check_output(args,cwd=ROOT,encoding='utf8').strip()


def plan_versions(commits, pulls, tags, declared):
    # Use first-parent order, including merges still waiting on the offline computer.
    previous=INITIAL
    result=[]
    for sha in commits:
        pr=pulls.get(sha)
        if pr and merged(pr,sha):
            chosen=advance(previous,declared(sha))
            if sha in tags:
                chosen=tags[sha]
                require(version(chosen)>version(previous),'Release tags out of order')
            result.append((chosen,pr))
            previous=chosen
        elif sha in tags and version(tags[sha])>version(previous):
            previous=tags[sha]
    return previous,result


def changelog(text, additions):
    header,*sections=text.split('\n## ')
    # Keep hand-written sections, even if earlier automatic entries aren't in main.
    by_version={section.splitlines()[0].strip():section.strip() for section in sections}
    blocks=[]
    for ver,pr in reversed(additions):
        blocks.append(by_version.pop(ver,None) or ver+'\n\n- '+title(pr['title']))
    blocks.extend(by_version.values())
    result=header.strip()+'\n\n'+'\n\n'.join('## '+s for s in blocks)+'\n'
    require(result.splitlines()[2]=='## '+additions[-1][0],'Check the latest changelog heading')
    return result


def output(k,v):
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf8') as f:
        print(f'{k}={v}',file=f)


def plan():
    sha=os.environ['GITHUB_SHA']
    event=os.environ['GITHUB_EVENT_NAME']
    require(os.environ['GITHUB_REPOSITORY']==REPO and os.environ['GITHUB_REF']=='refs/heads/main'
            and SHA.fullmatch(sha) and command('git','rev-parse','HEAD')==sha
            and event in ('push','workflow_dispatch'),'Unexpected CI context')
    preview=event=='workflow_dispatch'
    commits=command('git','rev-list','--first-parent','--reverse',BASELINE+'..'+sha).splitlines()
    # GitHub can take a few seconds to index an association after a merge.
    import time
    for delay in ([0] if preview else [0,5,15]):
        time.sleep(delay)
        pages=json.loads(command('gh','api','--paginate','--slurp',
            f'repos/{REPO}/pulls?state=closed&base=main&per_page=100'))
        pulls={p['merge_commit_sha']:p for page in pages for p in page if p.get('merged_at')}
        if preview or merged(pulls.get(sha,{}),sha):
            break
    else:
        print('Direct push. No signing candidate.')
        output('build','no')
        return
    tags={}
    for tag in command('git','tag','--merged','HEAD').splitlines():
        if VERSION.fullmatch(tag):
            tags[command('git','rev-list','-n','1',tag)]=tag
    previous,changes=plan_versions(commits,pulls,tags,lambda h:command('git','show',h+':VERSION'))
    if preview:
        current=advance(previous,(ROOT/'VERSION').read_text('utf8').strip())
        changes.append((current,dict(number=0,title='本地发布流程验证')))
    else:
        require(changes and merged(changes[-1][1],sha),'No corresponding main merge')
        current=changes[-1][0]
    log=ROOT/'docs/client/更新日志.md'
    updated=changelog(log.read_text('utf8'),changes)
    notes=[line[2:].strip() for line in updated.split('\n## ',2)[1].splitlines() if line.startswith('- ')]
    require(0<len(notes)<=60 and all(0<len(n)<=800 for n in notes),'Invalid release notes')
    log.write_text(updated,'utf8',newline='\n')
    (ROOT/'VERSION').write_text(current+'\n','utf8',newline='\n')
    guide=ROOT/'docs/client/使用说明.md'
    guide.write_text(guide.read_text('utf8').replace('hyrule-v1.2.2','hyrule-'+current)
                     .replace('在线更新 · v1.2.2','在线更新 · '+current)
                     .replace('直接导入 v1.2.2','直接导入 '+current),'utf8',newline='\n')
    run=int(os.environ['GITHUB_RUN_ID'])
    attempt=int(os.environ['GITHUB_RUN_ATTEMPT'])
    info=dict(version=current,sha=sha,pr=changes[-1][1]['number'],preview=preview,
              run=run,attempt=attempt,notes=notes)
    WORK.mkdir(exist_ok=True)
    (WORK/'plan.json').write_text(json.dumps(info,ensure_ascii=False),'utf8')
    output('artifact',artifact_name(preview,current,run,attempt))
    output('build','yes')
    print('Preview' if preview else 'PR '+str(info['pr']), current)


def collect():
    import publish
    from PyInstaller.archive.readers import CArchiveReader
    info=json.loads((WORK/'plan.json').read_bytes())
    require(info['version']==publish.VERSION and not (publish.OUT/'atlas-release.json').exists(),
            'Only unsigned new candidates are accepted')
    exe=publish.exe
    with exe.open('rb') as stream:
        require(stream.read(2)==b'MZ','Missing Windows executable')
    bundle=CArchiveReader(str(exe))
    # Treat bundled paths as Windows paths even in local tests.
    paths={n.replace('\\','/'):n for n in bundle.toc}
    for key in ('VERSION','更新日志.md','resources.json','src/web/page.html','src/AtlasWindow.dll','entry/hyrule.exe','Updater.exe'):
        require(key in paths,'Missing bundled file '+key)
    require(bundle.extract(paths['VERSION']).decode().strip()==info['version'],'Wrong embedded version')
    require(bundle.extract(paths['更新日志.md'])==(ROOT/'docs/client/更新日志.md').read_bytes(),'Stale notes')
    require(bundle.extract(paths['entry/hyrule.exe'])==(publish.OUT/'hyrule.exe').read_bytes(),'Bundled launcher mismatch')
    require(bundle.extract(paths['使用说明.md'])==(ROOT/'docs/client/使用说明.md').read_bytes(),'Stale guide')
    resources=inventory(ROOT/'data')
    require(set(resources)==set(FILES) and json.loads(bundle.extract(paths['resources.json']))==resources,
            'Embedded inventory is inconsistent')
    base=publish.choose_base('v1.0')['resources']
    dest=WORK/'candidate'
    dest.mkdir()
    for p in (exe,publish.OUT/'hyrule.exe',ROOT/'docs/client/使用说明.md',ROOT/'docs/client/更新日志.md'):
        shutil.copyfile(p,dest/p.name)
    (dest/'第三方许可.txt').write_bytes(publish.licenses())
    for key,sha in resources.items():
        if base[key]!=sha:
            target=dest/'data'/key
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(ROOT/'data'/key,target)
    info.update(resources=resources,program=digest(exe),launcher=digest(dest/'hyrule.exe'),
                public=digest(ROOT/'src/release-public.xml'))
    (dest/'candidate.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),'utf8')
    print('Verified Windows bundle, launcher, changelog and',len(resources),'resources')
    with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf8') as summary:
        summary.write('### hyrule '+info['version']+'\n\n')
        summary.write('手动验证完成，不会发布。\n' if info['preview'] else
                      '已生成待签名构建。本机完成签名后，GitHub 将组装并校验发行包。\n')


if __name__=='__main__':
    {'plan':plan,'collect':collect}[sys.argv[1]]()
