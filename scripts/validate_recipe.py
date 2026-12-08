#!/usr/bin/env python3
"""Static checks for the Kora txAdmin recipe. Requires PyYAML.

  validate_recipe.py              validate recipe.yaml, server.cfg, kora.sql, ...
  validate_recipe.py --list-json  print the parsed @kora blocks as JSON (fixture for other parsers)

Optional and dev blocks are commented out in recipe.yaml; this script also
uncomments every one of them and re-runs the schema checks on the result, so a
block that would break a deploy once enabled fails CI.
"""
from collections import Counter
from pathlib import Path
import json
import re
import sys
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recipe_blocks import GROUPS, ID_RE, KINDS, REQUIRED, parse_blocks, uncomment_all

ROOT = Path(__file__).resolve().parents[1]
# Which kinds may be depended upon by which (core never needs anything optional).
DEPENDABLE = {'core': {'core'}, 'default': {'core', 'default'}, 'optional': {'core', 'default', 'optional'},
              'dev': set(KINDS)}
FOLDERS = ('[cfx-default]', '[default-maps]', '[compat]', '[kora]', '[bridges]')
# [cfx-default] holds mapmanager, spawnmanager, ... only mapmanager is started, by name.
ENSURED_BY_NAME = {'[cfx-default]': 'mapmanager'}
errors = []


def check(condition, message):
    if not condition:
        errors.append(message)


def task_list(recipe):
    tasks = recipe.get('tasks', []) if isinstance(recipe, dict) else []
    return [t for t in tasks if isinstance(t, dict)] if isinstance(tasks, list) else []


def folder_of(block):
    return str(block['tasks'][0].get('dest', '') if block['tasks'] else '').removeprefix('./resources/').split('/')[0]


def check_task(block_id, task):
    check(task.get('action') == 'download_github', f'{block_id}: the task must be download_github')
    check(set(task) <= {'action', 'src', 'ref', 'dest', 'subpath'}, f'{block_id}: unknown task keys {sorted(set(task) - {"action", "src", "ref", "dest", "subpath"})}')
    for field in ('src', 'ref', 'dest'):
        check(isinstance(task.get(field), str) and task[field].strip(), f'{block_id}: task needs {field}')
    m = re.fullmatch(r'https://github\.com/([^/\s]+)/[^/\s]+', task.get('src') or '')
    check(m is not None, f'{block_id}: invalid GitHub repository URL {task.get("src")!r}')
    if m and m.group(1) == 'KoraFiveM':
        check(task.get('ref') == 'main', f'{block_id}: KoraFiveM repositories must use ref: main')
    dest = task.get('dest') or ''
    check(dest.startswith('./resources/'), f'{block_id}: dest must start with ./resources/')
    check(dest.removeprefix('./resources/').split('/')[0] in FOLDERS, f'{block_id}: dest must be inside one of {", ".join(FOLDERS)}')


def check_blocks(blocks, label):
    ids = {}
    for b in blocks:
        meta = b['meta']
        bid = f'{label}{meta.get("id") or "line " + str(b["line"])}'
        for key in REQUIRED:
            check(meta.get(key), f'{bid}: missing @kora {key}')
        check(not meta.get('id') or ID_RE.fullmatch(meta['id']), f'{bid}: id must be lower-kebab-case')
        check(meta.get('kind') in KINDS, f'{bid}: kind must be one of {", ".join(KINDS)}')
        check(meta.get('group') in GROUPS, f'{bid}: group must be one of {", ".join(GROUPS)}')
        check(meta.get('id') not in ids, f'{bid}: duplicate id')
        ids[meta.get('id')] = b
        check(len(b['tasks']) == 1, f'{bid}: a block holds exactly one task')
        if b['tasks'] and isinstance(b['tasks'][0], dict):
            check_task(bid, b['tasks'][0])
        if not label:
            check((meta.get('kind') in ('core', 'default')) == (b['live'] is True), f'{bid}: kind {meta.get("kind")} must be {"live" if meta.get("kind") in ("core", "default") else "commented out"}')
            check(not (meta.get('kind') in ('core', 'default') and meta.get('requires') == 'private'), f'{bid}: core/default resources must be public')
    seen = set()
    for b in blocks:
        meta = b['meta']
        bid = f'{label}{meta.get("id")}'
        for key in ('dependsOn', 'conflictsWith'):
            for ref in meta.get(key, []):
                check(ref in ids, f'{bid}: {key} references unknown id {ref}')
                check(ref != meta.get('id'), f'{bid}: {key} references itself')
        for ref in meta.get('dependsOn', []):
            check(ref in seen or ref not in ids, f'{bid}: dependsOn {ref} must appear earlier in the file')
            if ref in ids and meta.get('kind') in DEPENDABLE:
                check(ids[ref]['meta'].get('kind') in DEPENDABLE[meta['kind']], f'{bid}: a {meta["kind"]} resource cannot depend on {ref} ({ids[ref]["meta"].get("kind")})')
        both = set(meta.get('dependsOn', [])) & set(meta.get('conflictsWith', []))
        check(not both, f'{bid}: {sorted(both)} both depended on and conflicting')
        seen.add(meta.get('id'))
    for field in ('src', 'dest'):
        values = [b['tasks'][0].get(field) for b in blocks if b['tasks'] and isinstance(b['tasks'][0], dict)]
        dup = [x for x, n in Counter(values).items() if n > 1]
        check(not dup, f'{label}duplicate {field}: {dup}')


def main():
    for name in ('recipe.yaml', 'server.cfg', 'permissions.cfg', 'kora.sql', 'README.md'):
        check((ROOT / name).is_file(), f'Missing {name}')
    if errors:
        sys.exit('\n'.join('ERROR: ' + x for x in errors))
    text = (ROOT / 'recipe.yaml').read_text(encoding='utf-8')
    try:
        recipe = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        sys.exit(f'Invalid recipe YAML: {exc}')
    check(isinstance(recipe, dict), 'Recipe must be a mapping')
    recipe = recipe if isinstance(recipe, dict) else {}
    tasks = task_list(recipe)
    check(len(tasks) > 0, 'Recipe tasks must be a nonempty list')
    check(recipe.get('$engine') == 3, 'Expected txAdmin recipe engine 3')
    check(str(recipe.get('$onesync')) == 'on', 'Expected OneSync on')
    check(isinstance(recipe.get('version'), str) and re.fullmatch(r'\d+\.\d+\.\d+', recipe['version']), 'Recipe version must be x.y.z')
    check(any(t.get('action') == 'connect_database' for t in tasks), 'Missing connect_database')
    check(any(t.get('action') == 'query_database' and t.get('file') == './kora.sql' for t in tasks), 'Missing database creation task')
    check(any(t.get('action') == 'replace_string' and t.get('file') == './kora.sql' and t.get('search') == 'KORA_DATABASE_NAME' and t.get('replace') == '{{dbName}}' for t in tasks), 'Missing SQL database placeholder replacement')
    sql_idx = next((i for i, t in enumerate(tasks) if t.get('action') == 'query_database' and t.get('file') == './kora.sql'), len(tasks))
    check(any(t.get('action') == 'replace_string' and t.get('mode') == 'all_vars' and './kora.sql' in (t.get('file') if isinstance(t.get('file'), list) else [t.get('file')]) for t in tasks[:sql_idx]), 'Missing kora.sql all_vars substitution before query_database (hosts that do not expand {{dbName}} in template mode need it)')
    check(any(t.get('action') == 'replace_string' and t.get('mode') == 'all_vars' and './server.cfg' in (t.get('file') if isinstance(t.get('file'), list) else [t.get('file')]) for t in tasks), 'Missing server.cfg variable substitution')
    check(not any(t.get('action') == 'waste_time' for t in tasks), 'waste_time tasks are not allowed')
    check(not any(isinstance(t.get('file'), list) for t in tasks), 'Task `file` must be a single string, not a list (Apollo Panel reads a list as one literal path); split it into one task per file')

    blocks, parse_errors = parse_blocks(text)
    errors.extend(parse_errors)
    if '--list-json' in sys.argv:
        if errors:
            sys.exit('\n'.join('ERROR: ' + x for x in errors))
        print(json.dumps([{**b['meta'], 'live': b['live'], 'task': b['tasks'][0]} for b in blocks], indent=2))
        return
    check_blocks(blocks, '')

    # Every live download is either the bootstrap download or belongs to a block.
    downloads = [t for t in tasks if t.get('action') == 'download_github']
    bootstrap = [t for t in downloads if t.get('dest') == './tmp/kora-recipe']
    live = [b for b in blocks if b['live']]
    check(len(bootstrap) == 1, 'Expected exactly one bootstrap download into ./tmp/kora-recipe')
    check(len(downloads) == len(bootstrap) + len(live), 'Every download_github task must belong to an @kora block')
    check({(b['tasks'][0].get('src'), b['tasks'][0].get('dest')) for b in live if b['tasks']} == {(t.get('src'), t.get('dest')) for t in downloads if t not in bootstrap}, 'Live downloads differ from the live @kora blocks')

    # Round trip: uncomment every optional/dev block, then validate the result again.
    full_text = uncomment_all(text, blocks)
    try:
        full = yaml.safe_load(full_text)
    except yaml.YAMLError as exc:
        sys.exit(f'ERROR: recipe is invalid with every optional block enabled: {exc}')
    full_downloads = [t for t in task_list(full) if t.get('action') == 'download_github' and t.get('dest') != './tmp/kora-recipe']
    check(len(full_downloads) == len(blocks), f'With everything enabled expected {len(blocks)} downloads, got {len(full_downloads)}')
    full_blocks, full_errors = parse_blocks(full_text)
    errors.extend('[all enabled] ' + e for e in full_errors)
    for b in full_blocks:
        check(b['live'] is True, f'[all enabled] {b["meta"].get("id")}: still commented after uncommenting')
    check_blocks(full_blocks, '[all enabled] ')

    cfg = (ROOT / 'server.cfg').read_text(encoding='utf-8')
    sql = (ROOT / 'kora.sql').read_text(encoding='utf-8')
    for var in ('{{serverEndpoints}}', '{{maxClients}}', '{{svLicense}}', '{{dbConnectionString}}'):
        check(var in cfg, f'Missing txAdmin server.cfg placeholder: {var}')
    check('exec permissions.cfg' in cfg, 'server.cfg must load permissions.cfg')
    # FXServer splits a cfg line at ';' even inside a '#' comment, so the rest runs as a command.
    for cfg_name in ('server.cfg', 'permissions.cfg'):
        for number, line in enumerate((ROOT / cfg_name).read_text(encoding='utf-8').splitlines(), 1):
            check(not (line.lstrip().startswith('#') and ';' in line), f'{cfg_name}:{number}: comment contains ";" (FXServer runs the rest as a command)')
    check('https://docs.koraframe.work/' in cfg, 'Missing official Kora docs URL')
    check('kora_fivemanage_token' in cfg, 'Missing optional FiveManage token example')
    check('KORA_DATABASE_NAME' in sql, 'Missing database name marker in SQL')
    check('CREATE DATABASE IF NOT EXISTS' in sql.upper(), 'SQL must create the database')
    check(not re.search(r'\b(?:CREATE\s+TABLE|DROP\s+|TRUNCATE\s+|DELETE\s+FROM)\b', sql, re.I), 'SQL must not create tables or run destructive statements')
    for key in ('sv_projectName', 'sv_projectDesc', 'sv_hostname', 'locale', 'tags', 'banner_connecting', 'banner_detail', 'load_server_icon'):
        check(not any(re.match(r'^\s*(?:sets?\s+)?' + re.escape(key) + r'\b', line) for line in cfg.splitlines() if not line.lstrip().startswith('#')), f'Portal-managed listing setting still active: {key}')

    # server.cfg loads folders. Core resources start in dependency order (fxmanifest dependencies).
    ensures = re.findall(r'^ensure\s+(\S+)\s*$', cfg, re.M)
    commented = re.findall(r'^#\s*ensure\s+(\S+)\s*$', cfg, re.M)
    for folder in sorted({folder_of(b) for b in live if b['tasks']}):
        check(ENSURED_BY_NAME.get(folder, folder) in ensures, f'server.cfg must ensure {ENSURED_BY_NAME.get(folder, folder)} (holds live resources)')
    for b in full_blocks:
        folder = folder_of(b)
        check(ENSURED_BY_NAME.get(folder, folder) in ensures + commented, f'server.cfg needs an (optionally commented) ensure for {folder} used by {b["meta"].get("id")}')
    if '[compat]' in ensures and '[kora]' in ensures:
        check(ensures.index('[compat]') < ensures.index('[kora]'), 'ensure [compat] must come before ensure [kora]')
    check(not any(e in ('[pre]', '[standalone]', '[peds]') for e in ensures), 'server.cfg still ensures a folder of the old layout')

    if errors:
        for error in errors:
            print('ERROR:', error)
        sys.exit(1)
    counts = Counter(b['meta']['kind'] for b in blocks)
    print(f'PASS: {len(blocks)} blocks ({", ".join(f"{k} {counts[k]}" for k in KINDS)}), all enabled round trip OK, SQL and config checks')


main()
