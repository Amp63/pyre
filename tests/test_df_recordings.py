"""
Compares pyre's builds with what DiamondFire actually stores after placing them.

The recordings in tests/fixtures/df/ come from placing templates in game and scanning them back with CodeClient:
  - DF_CORPUS (helpers.py): hand-written templates, saved as tests/fixtures/df/<name>.json
  - the generated corpus (df_corpus_gen.py): every action, tag option, sub-action and event,
    saved per group as tests/fixtures/df/generated/<group>.json

To record or refresh them (Minecraft open, in code mode on a test plot, CodeClient API enabled):

    pytest tests/test_df_recordings.py --record-df                          # hand-written corpus
    pytest tests/test_df_recordings.py --record-df --df-corpus=set_var      # one generated group
    pytest tests/test_df_recordings.py --record-df --df-corpus=generated    # every generated group
    pytest tests/test_df_recordings.py --record-df --df-corpus=all

--df-corpus takes a comma-separated list of: manual, generated, all, or generated group names
(player_action, entity_action, game_action, set_var, control, select_obj, repeat,
if_player, if_entity, if_game, if_var, subactions, events).

Templates are placed in swap mode, which replaces templates with the same starting block, so other code
on the plot is left alone. If a selection doesn't fit on the plot, clear it in game and record the
groups in smaller batches. After a DF update, re-record and review the diff of tests/fixtures/df/.
"""

import json
import datetime
from functools import cache
from pathlib import Path
from typing import Callable

import pytest
from dfpyre import DFTemplate
from helpers import decode, normalize_df, starter_key, DF_CORPUS
from df_corpus_gen import generate_corpus

RECORDINGS_DIR = Path(__file__).parent / 'fixtures' / 'df'

MANUAL_STARTERS = {starter_key(decode(make_template())) for make_template in DF_CORPUS.values()}
GENERATED_GROUPS = generate_corpus(MANUAL_STARTERS)

# {template name: (generated group, or None for the hand-written corpus, template factory)}
ALL_TEMPLATES: dict[str, tuple[str | None, Callable[[], DFTemplate]]] = {
    **{name: (None, make_template) for name, make_template in DF_CORPUS.items()},
    **{name: (group, make_template) for group, templates in GENERATED_GROUPS.items() for name, make_template in templates.items()},
}


def manual_recording_path(name: str) -> Path:
    return RECORDINGS_DIR / f'{name}.json'


def group_recording_path(group: str) -> Path:
    return RECORDINGS_DIR / 'generated' / f'{group}.json'


@cache
def load_group_recording(group: str) -> dict[str, dict]:
    path = group_recording_path(group)
    if not path.exists():
        return {}
    return json.loads(path.read_text())['templates']


def load_recording(name: str) -> dict | None:
    group, _ = ALL_TEMPLATES[name]
    if group is None:
        path = manual_recording_path(name)
        return json.loads(path.read_text())['template'] if path.exists() else None
    return load_group_recording(group).get(name)


def select_templates(selection: str) -> list[str]:
    selected = set()
    for selector in (s.strip() for s in selection.split(',') if s.strip()):
        if selector == 'all':
            selected |= set(ALL_TEMPLATES)
        elif selector == 'manual':
            selected |= set(DF_CORPUS)
        elif selector == 'generated':
            selected |= {name for name, (group, _) in ALL_TEMPLATES.items() if group is not None}
        elif selector in GENERATED_GROUPS:
            selected |= set(GENERATED_GROUPS[selector])
        else:
            raise pytest.UsageError(f'Unknown --df-corpus selection "{selector}". Use manual, generated, all, or one of: {", ".join(GENERATED_GROUPS)}')
    return [name for name in ALL_TEMPLATES if name in selected]  # Keep a stable order


def record_templates(names: list[str], notify) -> set[str]:
    """Places the templates, scans the plot, and saves each one as DF stored it. Returns the names that weren't found."""
    from codeclient import CodeClientSession

    templates = {name: ALL_TEMPLATES[name][1]().build() for name in names}
    names_by_starter = {starter_key(decode(code)): name for name, code in templates.items()}

    with CodeClientSession(notify) as cc:
        cc.authorize()
        cc.ensure_code_mode()
        notify(f'Placing {len(templates)} templates...')
        cc.place(list(templates.values()), mode='swap', timeout=max(30, len(templates)))
        scanned = cc.scan(timeout=max(30, len(templates) / 2))

    found: dict[str, dict] = {}
    for template_dict in scanned:
        name = names_by_starter.get(starter_key(template_dict))
        if name is None:
            continue  # Other code on the plot
        if name in found:
            notify(f'Warning: more than one "{name}" template on the plot; keeping the first')
            continue
        found[name] = template_dict

    recorded_at = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    groups: dict[str, dict[str, dict]] = {}
    for name, template_dict in found.items():
        group, _ = ALL_TEMPLATES[name]
        if group is None:
            path = manual_recording_path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({'recorded_at': recorded_at, 'template': template_dict}, indent=2) + '\n')
        else:
            groups.setdefault(group, {})[name] = template_dict

    for group, group_templates in groups.items():
        # Each group is rewritten as a whole, so templates that no longer exist don't linger
        path = group_recording_path(group)
        path.parent.mkdir(parents=True, exist_ok=True)
        ordered = {name: group_templates[name] for name in GENERATED_GROUPS[group] if name in group_templates}
        path.write_text(json.dumps({'recorded_at': recorded_at, 'templates': ordered}, indent=1) + '\n')
        load_group_recording.cache_clear()

    missing = set(templates) - set(found)
    notify(f'Recorded {len(found)} template(s) to {RECORDINGS_DIR}' + (f'; not found in scan: {", ".join(sorted(missing))}' if missing else ''))
    return missing


@pytest.fixture(scope='session')
def missing_recordings(pytestconfig) -> set[str]:
    """Names that were placed but not found in the scan (only when recording)."""
    if not pytestconfig.getoption('--record-df'):
        return set()

    capture = pytestconfig.pluginmanager.getplugin('capturemanager')
    def notify(message: str):
        with capture.global_and_fixture_disabled():
            print(f'\n[record-df] {message}')
    return record_templates(select_templates(pytestconfig.getoption('--df-corpus')), notify)


def block_skeleton(template_dict: dict) -> list[tuple]:
    return [(b.get('block'), b.get('action') or b.get('data') or b.get('direct'), b.get('subAction')) for b in template_dict['blocks']]


def test_df_corpus_starters_are_unique():
    starters = [starter_key(decode(make_template())) for _, make_template in ALL_TEMPLATES.values()]
    assert len(starters) == len(set(starters))


def test_generated_corpus_builds_without_warnings(capsys):
    for group, templates in GENERATED_GROUPS.items():
        for make_template in templates.values():
            make_template().build()
    assert 'WARNING' not in capsys.readouterr().out


@pytest.mark.parametrize('name', ALL_TEMPLATES)
def test_build_matches_df_recording(name, missing_recordings):
    if name in missing_recordings:
        pytest.fail(f'"{name}" was placed but not found in the scan (did DF refuse to place it?)')
    recorded = load_recording(name)
    group, make_template = ALL_TEMPLATES[name]
    if recorded is None:
        selection = 'manual' if group is None else group
        pytest.skip(f'No recording for "{name}"; run pytest --record-df --df-corpus={selection} with Minecraft open')

    built = decode(make_template())
    if block_skeleton(built) != block_skeleton(recorded):
        pytest.fail(f'"{name}" no longer has the same blocks as its recording (the corpus or actiondump changed); re-record with --df-corpus={group or "manual"}')
    assert normalize_df(built) == normalize_df(recorded)
