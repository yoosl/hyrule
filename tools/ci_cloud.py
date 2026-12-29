"""Assemble one locally authorized Windows release on GitHub. No signing key here."""
import base64
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.extend([str(ROOT/'tools'),str(ROOT/'src')])
from ci_policy import APPROVAL, REPO, SHA, require, version
from ci_worker import (Github, assemble, digest, draft_ok, inventory, jsonbytes, manifest,
                       unpack, validate_assets, zip_names)
from release_archives import check_archive
import binary_delta


# The same .NET signature scheme and public key as the Windows client.
VERIFY=r"""
$ErrorActionPreference='Stop'
$rsa=[System.Security.Cryptography.RSA]::Create()
try {
    $rsa.FromXmlString([IO.File]::ReadAllText($env:HYRULE_PUBLIC_KEY))
    $item=[Console]::In.ReadToEnd() | ConvertFrom-Json
    if (-not $rsa.VerifyData([Convert]::FromBase64String($item.payload),
            [Convert]::FromBase64String($item.signature),
            [Security.Cryptography.HashAlgorithmName]::SHA256,
            [Security.Cryptography.RSASignaturePadding]::Pkcs1)) {exit 1}
} finally { $rsa.Dispose() }
"""


def verified(raw,key):
    require(0<len(raw)<=131072,'Envelope size out of bounds')
    item=json.loads(raw)
    require(set(item)=={'payload','signature'} and raw==jsonbytes(item),'Noncanonical envelope')
    data=base64.b64decode(item['payload'],validate=True)
    require(len(base64.b64decode(item['signature'],validate=True))==384,'Invalid signature length')
    result=subprocess.run(['pwsh.exe','-NoProfile','-NonInteractive','-Command',VERIFY],
                          input=raw,env=dict(os.environ,HYRULE_PUBLIC_KEY=str(key)),
                          stdout=subprocess.DEVNULL,timeout=30)
    require(result.returncode==0,'Invalid local signature')
    decoded=json.loads(data)
    require(jsonbytes(decoded)==data,'Noncanonical signed message')
    return decoded


def authorize(encoded,key,env):
    require(env.get('GITHUB_REPOSITORY')==REPO and env.get('GITHUB_REF')=='refs/heads/main'
            and env.get('GITHUB_EVENT_NAME')=='workflow_dispatch'
            and env.get('GITHUB_ACTOR')==env.get('GITHUB_TRIGGERING_ACTOR')==REPO.split('/')[0]
            and 0<len(encoded)<8192,'Not an authorized dispatch')
    job=verified(base64.b64decode(encoded,validate=True),key)
    require(job.get('kind')==APPROVAL and job.get('repo')==REPO
            and SHA.fullmatch(job['ref']) and job['ref']==env.get('GITHUB_SHA'),
            'Wrong dispatch identity or main ref')
    source=job['source']
    require(set(source)=={'run','attempt','pr','sha','preview','version'}
            and source['preview'] is False and SHA.fullmatch(source['sha'])
            and version(source['version'])>version(job['baseline'])
            and all(type(n) is int and n>0 for n in (job['draft'],job['artifact'],
                    source['run'],source['attempt'],source['pr'],job['workflow_id'])),
            'Approval is not for a production PR')
    return job


def make_archives(work,meta,changed,artifact,base,raw,data,patch):
    """Require exact signed program, resource and document bytes, including the license."""
    issued=int(dt.datetime.fromisoformat(artifact['created_at']).timestamp())
    expected,inputs=manifest(work,meta,changed,issued,base)
    dest=work/'assets'
    dest.mkdir()
    (dest/'latest.json').write_bytes(raw)
    if 'delta' in data:
        spec=binary_delta.descriptor(data)
        require(spec and patch and len(patch)==spec['size'] and binary_delta.sha(patch)==spec['sha256'],
                'Invalid patch')
        expected['delta']=spec
        (dest/(spec['sha256']+'.bin')).write_bytes(patch)
    require(jsonbytes(data)==jsonbytes(expected),'Candidate differs from signed manifest')
    assemble(work,meta,changed,dest,data,inputs)

    def check_raw(embedded,_fresh):
        require(embedded==raw,'Different embedded manifest')
        return data

    archives=zip_names(meta['version'])
    for name in archives:
        check_archive(dest/name,data['version'],name.endswith('-update.zip'),check_raw,
                      data['entryHashes']['hyrule.exe'],changed,data['entryHashes']['更新日志.md'])
    import zipfile
    with zipfile.ZipFile(dest/('hyrule-'+meta['version']+'.zip')) as z:
        require(z.read('说明/第三方许可.txt')==(work/'第三方许可.txt').read_bytes(),
                'License mismatch')
    items=inventory(data,raw)
    items.update({n:((dest/n).stat().st_size,digest(dest/n)) for n in archives})
    require(set(p.name for p in dest.iterdir())==set(items),'Unexpected local assets')
    for name,identity in items.items():
        require(((dest/name).stat().st_size,digest(dest/name))==identity,'Corrupt archive input')
    return dest,items


class Cloud(Github):
    """The runner only downloads authorized inputs and uploads missing draft files."""
    def __init__(self,job,key):
        self.gh=shutil.which('gh')
        self.env=dict(os.environ,GH_NO_UPDATE_NOTIFIER='1',GH_PROMPT_DISABLED='1',GH_HOST='github.com')
        self.cfg=dict(workflow=job['workflow'],workflow_id=job['workflow_id'],public=digest(key),
                      resources=json.loads((ROOT/'versions/v1.0.json').read_bytes())['resources'])

    def check_draft(self,job):
        path='releases/'+str(job['draft'])
        draft_ok(self.api(path),job['source'],job['artifact'])
        require(self.latest()==job['baseline'],'Baseline moved')
        v=job['source']['version']
        require(not any(t['ref']=='refs/tags/'+v for t in self.api('git/matching-refs/tags/'+v)),
                'Existing tag will not be replaced')

    def read_asset(self,assets,name,sha,limit):
        a=assets[name]
        require(a['state']=='uploaded' and 0<a['size']<=limit and a['digest']=='sha256:'+sha,
                'Incorrect draft asset identity')
        raw=self.call('api','-H','Accept: application/octet-stream',
                      f'repos/{REPO}/releases/assets/{int(a["id"])}',timeout=300)
        require(len(raw)==a['size'] and hashlib.sha256(raw).hexdigest()==sha,'Corrupt draft asset')
        return raw

    def run(self,job,key,work):
        source=job['source']
        self.check_draft(job)
        artifact=self.api('actions/artifacts/'+str(job['artifact']))
        require(artifact['id']==job['artifact'] and artifact['digest']==job['digest']
                and self.check_source(artifact,False)==source,'Wrong build provenance')
        assets=self.assets(job['draft'])
        index={a['name']:a for a in assets}
        raw=self.read_asset(index,'latest.json',job['manifest'],131072)
        data=verified(raw,key)
        expected=inventory(data,raw)
        validate_assets(assets,expected,zip_names(source['version']))
        patch=None
        if 'delta' in data:
            spec=data['delta']
            patch=self.read_asset(index,spec['sha256']+'.bin',spec['sha256'],spec['size'])
            previous=self.previous_program(work,source['version'])
            require(previous and binary_delta.sha(previous)==spec['base'],'Patch base changed')
            binary_delta.apply(previous,patch,spec,data['files']['program'])
            print('Verified patch against the previous public program',flush=True)
        print('Verified local authorization, PR, artifact and update signature',flush=True)
        self.download(artifact,work/'download.zip')
        meta,changed=unpack(work/'download.zip',work,source,self.cfg)
        dest,items=make_archives(work,meta,changed,artifact,ROOT/'data',raw,data,patch)
        print('Verified both archives and',len(items),'release files',flush=True)
        self.complete(job,dest,items)

    def complete(self,job,dest,items):
        rid=job['draft']
        v=job['source']['version']
        self.check_draft(job)
        missing=set(items)-validate_assets(self.assets(rid),items)
        if missing:
            print('Uploading',len(missing),'assets,',sum(items[n][0] for n in missing),'bytes',flush=True)
            self.call('release','upload',v,'-R',REPO,*(dest/n for n in sorted(missing)),timeout=1800)
            time.sleep(3)
        self.check_draft(job)
        require(validate_assets(self.assets(rid),items)==set(items),'Incomplete draft')
        body=(dest.parent/'Release.md').read_text('utf8')
        payload=dest.parent/'publish.json'
        payload.write_bytes(jsonbytes(dict(draft=False,make_latest='true',body=body)))
        self.call('api','--method','PATCH',f'repos/{REPO}/releases/{rid}','--input',payload)
        time.sleep(5)
        final=self.api('releases/'+str(rid))
        require(not final['draft'] and not final['prerelease'] and self.latest()==v
                and self.api('commits/'+v)['sha']==job['source']['sha']
                and final['body'].replace('\r\n','\n').strip()==body.strip()
                and validate_assets(self.assets(rid),items)==set(items),'Check published release')
        print('Published',v,'and verified',len(items),'assets')


if __name__=='__main__':
    key=ROOT/'src/release-public.xml'
    job=authorize(os.environ.pop('HYRULE_APPROVAL'),key,os.environ)
    with tempfile.TemporaryDirectory() as tmp:
        Cloud(job,key).run(job,key,Path(tmp))
