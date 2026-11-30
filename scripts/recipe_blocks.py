"""Parser for the `# @kora` resource blocks of recipe.yaml (spec: README.md).

Shared by validate_recipe.py and check_resources.py. A block is a run of
`# @kora key: value` lines followed by exactly one download task, either live
(kind core/default) or commented out with a leading `# ` (kind optional/dev).
"""
import re
import yaml

KEYS = {'id', 'kind', 'group', 'dependsOn', 'conflictsWith', 'requires', 'description', 'section',
        'title', 'docsPath', 'entryPage', 'release'}
REPEATABLE = {'release'}
RELEASE_RE = re.compile(r'(\S+) (-|\S+) ([0-9a-f]{40})((?: (?:docsPath|entryPage)=\S+)*)')
REQUIRED = ('id', 'kind', 'group', 'description')
KINDS = ('core', 'default', 'optional', 'dev')
GROUPS = ('framework', 'gameplay', 'standalone', 'maps', 'compat', 'bridges', 'peds', 'tools')
LISTS = ('dependsOn', 'conflictsWith')
ID_RE = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
META_RE = re.compile(r'# @kora (\S+?):[ \t]*(.*?)[ \t]*')
COMMENTED_BODY = re.compile(r'# (?:- |  \S)')
LIVE_BODY = re.compile(r'(?:- |  \S)')


def parse_blocks(text):
    """Return (blocks, errors). Each block: meta dict, live bool, body (uncommented lines), line."""
    blocks, errors = [], []
    cur = None

    def close():
        nonlocal cur
        if cur is not None:
            blocks.append(cur)
            cur = None

    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith('# @kora'):
            m = META_RE.fullmatch(line)
            if not m:
                errors.append(f'line {number}: malformed @kora line (expected "# @kora key: value")')
                continue
            if cur is None or cur['body']:
                close()
                cur = {'meta': {}, 'live': None, 'body': [], 'line': number}
            key, value = m.groups()
            if key not in KEYS:
                errors.append(f'line {number}: unknown @kora key {key!r}')
            elif key in REPEATABLE:
                cur['meta'].setdefault(key, []).append(value)
            elif key in cur['meta']:
                errors.append(f'line {number}: duplicate @kora key {key!r}')
            else:
                cur['meta'][key] = value
        elif cur is not None and COMMENTED_BODY.match(line) and cur['live'] in (None, False):
            cur['live'] = False
            cur['body'].append(line[2:])
        elif cur is not None and LIVE_BODY.match(line) and cur['live'] in (None, True):
            cur['live'] = True
            cur['body'].append(line)
        else:
            if cur is not None and not cur['body']:
                errors.append(f'line {cur["line"]}: @kora metadata without a task')
            close()
    if cur is not None and not cur['body']:
        errors.append(f'line {cur["line"]}: @kora metadata without a task')
    close()

    for b in blocks:
        for key in LISTS:
            if key in b['meta']:
                m = re.fullmatch(r'\[(.*)\]', b['meta'][key])
                if not m:
                    errors.append(f'{b["meta"].get("id", "?")}: {key} must be a flow list like [a, b]')
                    b['meta'][key] = []
                else:
                    b['meta'][key] = [x.strip() for x in m.group(1).split(',') if x.strip()]
        rid = b['meta'].get('id', '?')
        versions = set()
        for rel in b['meta'].get('release', []):
            m = RELEASE_RE.fullmatch(rel)
            if not m:
                errors.append(f'{rid}: release must be "<version> <tag or -> <40-hex commit> [docsPath=..] [entryPage=..]", got {rel!r}')
            elif m.group(1) in versions:
                errors.append(f'{rid}: duplicate release {m.group(1)}')
            else:
                versions.add(m.group(1))
        if 'entryPage' in b['meta'] and 'docsPath' not in b['meta']:
            errors.append(f'{rid}: entryPage needs docsPath')
        try:
            tasks = yaml.safe_load('\n'.join(b['body']))
        except yaml.YAMLError as exc:
            errors.append(f'{b["meta"].get("id", "?")}: block body is not valid YAML: {exc}')
            tasks = None
        b['tasks'] = tasks if isinstance(tasks, list) else []
        if tasks is not None and not isinstance(tasks, list):
            errors.append(f'{b["meta"].get("id", "?")}: block body must be a YAML task list')
    return blocks, errors


def uncomment_all(text, blocks):
    """recipe.yaml text with every commented block turned into live tasks."""
    lines = text.splitlines()
    for b in blocks:
        if b['live'] is False:
            start = b['line'] - 1
            while not lines[start].startswith('# - '):
                start += 1
            for i in range(start, start + len(b['body'])):
                lines[i] = lines[i][2:]
    return '\n'.join(lines) + '\n'
