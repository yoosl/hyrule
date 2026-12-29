"""Pure rules shared by the CI build and the installed, independent release worker."""
import re

REPO='yoosl/hyrule'
BASELINE='0638f3cd4f13775d49384ba0b80ccc1007baf5cb923dfe86294c66995c9be28f'
INITIAL='v1.2.2'
FLOW='.github/workflows/hyrule.yml'
ASSEMBLY='.github/workflows/assemble.yml'
# The installed publisher checks these Git objects before authorizing the main ref.
CLOUD_FILES=(ASSEMBLY,FLOW,'tools/ci_cloud.py','tools/ci_worker.py','tools/ci_policy.py',
             'tools/release_archives.py','src/binary_delta.py','src/single_file.py',
             'src/release-public.xml','versions/v1.0.json')
APPROVAL='hyrule-release-assembly-v1'
VERSION=re.compile(r'v([1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,2})(?:\.(0|[1-9][0-9]{0,2}))?')
SHA=re.compile(r'[0-9a-f]{64}')
FILES=('images.zip','items.json','land.json','lookup.json','wardrobe.json',
       'workshop.json','world.json','world_state.json')+tuple(
    f'hd/{layer}-{i}.zip' for layer in ('ground','sky','depths') for i in range(5))
DOCS=('使用说明.md','更新日志.md','第三方许可.txt')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def version(s):
    m=VERSION.fullmatch(s)
    require(m, 'Invalid client version')
    return tuple(map(int,m.groups('0')))


def manifest_version(tag):
    """Match the legacy launcher grammar without changing the public release tag."""
    version(tag)
    return tag[:-2] if tag.count('.') == 2 and tag.endswith('.0') else tag


def advance(previous, requested):
    major, minor, patch=version(previous)
    if version(requested)>(major,minor,patch):
        return requested
    if patch<999:
        return f'v{major}.{minor}.{patch+1}'
    if minor<999:
        return f'v{major}.{minor+1}'
    require(major<999,'Version limit reached')
    return f'v{major+1}.0'


def merged(pr, sha):
    base=pr.get('base') or {}
    return bool(pr.get('merged_at') and pr.get('merge_commit_sha')==sha
                and base.get('ref')=='main' and (base.get('repo') or {}).get('full_name')==REPO)


def title(s):
    # Never evaluate PR titles as shell commands, Markdown, HTML or runner instructions.
    s=' '.join(s.split())
    s=re.sub(r'(?<![a-zA-Z])(?:[A-Z][0-9]+)(?![a-zA-Z])','',s)
    s=re.sub(r'[^\w\u3000-\u303f，。：；！？（）· +.,-]','',s)
    return s.strip(' -.:：')[:160] or '更新客户端功能'


def artifact_name(preview, version_name, run_id, attempt):
    return f'{"preview" if preview else "candidate"}-{version_name}-{run_id}-{attempt}'


def eligible(run):
    return (run.get('event')=='push' and run.get('head_branch')=='main' and
            run.get('status')=='completed' and run.get('conclusion')=='success' and
            run.get('path')==FLOW and (run.get('head_repository') or {}).get('full_name')==REPO
            and SHA.fullmatch(run.get('head_sha') or '') is not None)
