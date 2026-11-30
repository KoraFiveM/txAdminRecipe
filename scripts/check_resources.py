#!/usr/bin/env python3
"""Check that every repository and ref referenced by recipe.yaml is reachable without credentials.

Covers live and commented-out (optional/dev) blocks. Blocks marked `@kora requires: private`
are skipped: they are not public, so the anonymous API cannot see them.
"""
from pathlib import Path
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import yaml

sys.path.insert(0,str(Path(__file__).resolve().parent))
from recipe_blocks import parse_blocks

root=Path(__file__).resolve().parents[1]
text=(root/'recipe.yaml').read_text(encoding='utf-8')
blocks,parse_errors=parse_blocks(text)
if parse_errors: sys.exit('\n'.join(parse_errors))
tasks=[t for t in yaml.safe_load(text)['tasks'] if t.get('action')=='download_github']
tasks+=[b['tasks'][0] for b in blocks if not b['live'] and b['meta'].get('requires')!='private']
repos={}
for task in tasks:
    parts=urllib.parse.urlparse(task['src']).path.strip('/').split('/')
    if len(parts)!=2: continue
    repos.setdefault((parts[0],parts[1]),set()).add(task.get('ref') or 'HEAD')
skipped=[b['meta']['id'] for b in blocks if b['meta'].get('requires')=='private']
if skipped: print('Skipped (requires: private):',', '.join(skipped))

token=os.getenv('GITHUB_TOKEN','')
headers={'Accept':'application/vnd.github+json','User-Agent':'Kora-recipe-resource-check','X-GitHub-Api-Version':'2022-11-28'}
if token: headers['Authorization']='Bearer '+token
errors=[]
def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=15) as response:
        return json.load(response)

for (owner,repo),refs in sorted(repos.items()):
    api=f'https://api.github.com/repos/{urllib.parse.quote(owner)}/{urllib.parse.quote(repo)}'
    try:
        if get_json(api).get('private'):
            errors.append(f'{owner}/{repo}: repository is private (mark the block "@kora requires: private")')
            print('FAIL',errors[-1])
            continue
    except (urllib.error.URLError,TimeoutError,ValueError) as e:
        errors.append(f'{owner}/{repo}: {e}')
        print('FAIL',errors[-1])
        continue
    for ref in sorted(refs):
        try:
            if not get_json(f'{api}/commits/{urllib.parse.quote(ref,safe="")}').get('sha'): raise ValueError('Missing commit SHA')
            print(f'OK   {owner}/{repo}@{ref}')
        except urllib.error.HTTPError as e:
            message={404:'not found, private, or branch missing',403:'forbidden or API rate limit',401:'bad credentials'}.get(e.code,f'HTTP {e.code}')
            errors.append(f'{owner}/{repo}@{ref}: {message}')
            print('FAIL',errors[-1])
        except (urllib.error.URLError,TimeoutError,ValueError) as e:
            errors.append(f'{owner}/{repo}@{ref}: {e}')
            print('FAIL',errors[-1])
if errors:
    print(f'\nFAILED: {len(errors)} of {sum(map(len,repos.values()))} resource refs unavailable.')
    sys.exit(1)
print(f'PASS: {len(repos)} public repositories and all referenced branches reachable')
