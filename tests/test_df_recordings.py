"""
Compares pyre's builds with what DiamondFire actually stores after placing them.

The recordings in tests/fixtures/df/ come from placing DF_CORPUS in game and scanning it back with CodeClient.
To record or refresh them (Minecraft open, in code mode on a test plot, CodeClient API enabled):

    pytest tests/test_df_recordings.py --record-df

Templates are placed in swap mode, which replaces templates with the same starting block, so other code
on the plot is left alone. After a DF update, re-record and review the diff of tests/fixtures/df/.
"""

import json
import datetime
from pathlib import Path

import pytest
from helpers import decode, normalize_df, starter_key, DF_CORPUS

RECORDINGS_DIR = Path(__file__).parent / 'fixtures' / 'df'


def recording_path(name: str) -> Path:
    return RECORDINGS_DIR / f'{name}.json'


def record_corpus(notify) -> set[str]:
    """Places DF_CORPUS, scans the plot, and saves each template as DF stored it. Returns the names that weren't found."""
    from codeclient import CodeClientSession

    templates = {name: make_template().build() for name, make_template in DF_CORPUS.items()}
    names_by_starter = {starter_key(decode(code)): name for name, code in templates.items()}

    with CodeClientSession(notify) as cc:
        cc.authorize()
        cc.ensure_code_mode()
        notify(f'Placing {len(templates)} templates...')
        cc.place(list(templates.values()), mode='swap')
        scanned = cc.scan()

    recorded_at = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    found = set()
    RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
    for template_dict in scanned:
        name = names_by_starter.get(starter_key(template_dict))
        if name is None:
            continue  # Other code on the plot
        if name in found:
            notify(f'Warning: more than one "{name}" template on the plot; keeping the first')
            continue
        found.add(name)
        recording = {'recorded_at': recorded_at, 'template': template_dict}
        recording_path(name).write_text(json.dumps(recording, indent=2) + '\n')

    missing = set(templates) - found
    notify(f'Recorded {len(found)} template(s) to {RECORDINGS_DIR}' + (f'; not found in scan: {", ".join(sorted(missing))}' if missing else ''))
    return missing


@pytest.fixture(scope='session')
def missing_recordings(pytestconfig) -> set[str]:
    """Names that failed to record in this run (only when recording)."""
    if not pytestconfig.getoption('--record-df'):
        return set()

    capture = pytestconfig.pluginmanager.getplugin('capturemanager')
    def notify(message: str):
        with capture.global_and_fixture_disabled():
            print(f'\n[record-df] {message}')
    return record_corpus(notify)


def test_df_corpus_starters_are_unique():
    starters = [starter_key(decode(make_template())) for make_template in DF_CORPUS.values()]
    assert len(starters) == len(set(starters))


@pytest.mark.parametrize('name', DF_CORPUS)
def test_build_matches_df_recording(name, missing_recordings):
    if name in missing_recordings:
        pytest.fail(f'"{name}" was placed but not found in the scan (did DF refuse to place it?)')
    path = recording_path(name)
    if not path.exists():
        pytest.skip(f'No recording for "{name}"; run pytest --record-df with Minecraft open')

    recorded = json.loads(path.read_text())['template']
    assert normalize_df(decode(DF_CORPUS[name]())) == normalize_df(recorded)
