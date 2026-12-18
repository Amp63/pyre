"""
Consistency checks between the bundled actiondump, the hand-written lookup tables, and the generated
action classes. These are most useful right after updating to a new DiamondFire patch.
"""

import inspect
import json
import pytest
import dfpyre.export.action_classes as action_classes
from dfpyre import *
from dfpyre.core.actiondump import ACTION_DATA, ACTIONDUMP, SUBACTION_LOOKUP, DEPRECATED_ACTIONS_PATH, CODEBLOCK_ID_LOOKUP
from dfpyre.gen.action_gen_data import CODEBLOCK_LOOKUP, CLASS_ALIASES, get_method_name_and_aliases
from dfpyre.gen import action_literals
from dfpyre.scripts.action_gen import remove_unbalanced_parens
from dfpyre.util.util import flatten


def generated_methods():
    params = []
    for codeblock_type, (class_name, _) in CODEBLOCK_LOOKUP.items():
        cls = getattr(action_classes, class_name)
        for method_name, member in vars(cls).items():
            if isinstance(member, staticmethod):
                params.append(pytest.param(codeblock_type, cls, method_name, member.__func__, id=f'{class_name}.{method_name}'))
    return params


def call_with_placeholders(func):
    """Call a generated method, passing None for every required argument."""
    kwargs = {
        name: None for name, p in inspect.signature(func).parameters.items()
        if p.default is inspect.Parameter.empty and p.kind is not inspect.Parameter.VAR_POSITIONAL
    }
    result = func(**kwargs)
    if isinstance(result, DFTemplate):
        return result.codeblocks
    return list(flatten([result]))


# --- Actiondump structure ---

def test_every_codeblock_type_has_actions():
    for codeblock_type in CODEBLOCK_ID_LOOKUP.values():
        assert ACTION_DATA[codeblock_type], codeblock_type


@pytest.mark.parametrize('codeblock_type', ACTION_DATA)
def test_tags_are_well_formed(codeblock_type):
    for action_name, action in ACTION_DATA[codeblock_type].items():
        slots = [t.slot for t in action.tags]
        assert len(slots) == len(set(slots)), f'{action_name}: duplicate tag slots'
        for tag in action.tags:
            assert 0 <= tag.slot <= 26, f'{action_name}.{tag.name}: slot {tag.slot}'
            assert tag.default in [o.name for o in tag.options], f'{action_name}.{tag.name}: default not an option'


def test_subaction_lookup_points_to_real_actions():
    for sub_action, (codeblock_type, action_name) in SUBACTION_LOOKUP.items():
        assert action_name in ACTION_DATA[codeblock_type], sub_action


def test_every_condition_has_a_subaction():
    """Every current condition must be usable as a sub-action."""
    covered = {tuple(v) for v in SUBACTION_LOOKUP.values()}
    missing = [
        f'{codeblock_type}:{action_name!r}'
        for codeblock_type in ('if_player', 'if_entity', 'if_var', 'if_game')
        for action_name, action in ACTION_DATA[codeblock_type].items()
        if not action.is_deprecated and (codeblock_type, action_name) not in covered
    ]
    assert not missing, missing


def test_subaction_literal_matches_lookup():
    """action_literals.py must be regenerated after the actiondump changes."""
    assert set(action_literals.SUBACTION.__args__) == set(SUBACTION_LOOKUP)


@pytest.mark.parametrize('codeblock_type,action_name,expected_id', [
    ('if_player', 'IsNear', 'PIsNear'),                 # alias
    ('if_player', 'HasRoomForItem', 'PHasRoomForItem'), # alias
    ('if_entity', ' IsRiding ', 'EIsRiding'),           # alias
    ('if_var', 'ItemEquals', 'VItemEquals'),            # alias
    ('if_player', ' IsRiding ', ' IsRiding '),          # subAction field
    ('if_player', 'HasPotion', 'HasPotion'),            # subAction field takes priority over the alias "HasEffect"
    ('if_var', 'StringMatches', 'StringMatches'),       # subAction field takes priority over the alias " TextMatches "
    ('if_game', 'IsSigningBook', 'IsSigningBook'),
])
def test_condition_sub_action_ids(codeblock_type, action_name, expected_id):
    # These IDs were verified against what DF stores, using CodeClient recordings
    assert ACTION_DATA[codeblock_type][action_name].sub_action_id == expected_id
    assert SUBACTION_LOOKUP[expected_id] == (codeblock_type, action_name)


def test_only_conditions_have_sub_action_ids():
    for codeblock_type, actions in ACTION_DATA.items():
        for action_name, action in actions.items():
            is_condition = codeblock_type in {'if_player', 'if_entity', 'if_game', 'if_var'}
            assert (action.sub_action_id is not None) == is_condition, f'{codeblock_type}:{action_name}'


def test_legacy_subactions_map_to_current_ids():
    from dfpyre.core.actiondump import LEGACY_SUBACTIONS
    assert LEGACY_SUBACTIONS
    assert not set(LEGACY_SUBACTIONS) & set(SUBACTION_LOOKUP)
    assert set(LEGACY_SUBACTIONS.values()) <= set(SUBACTION_LOOKUP)


@pytest.mark.parametrize('sub_action', SUBACTION_LOOKUP)
def test_subaction_builds_with_condition_tags(sub_action):
    codeblock_type, action_name = SUBACTION_LOOKUP[sub_action]
    block = SelectObject.FilterCondition(sub_action=sub_action).build()
    expected_tags = {t.name for t in ACTION_DATA[codeblock_type][action_name].tags}
    actual_tags = {i['item']['data']['tag'] for i in block['args']['items'] if i['item']['id'] == 'bl_tag'}
    assert block['subAction'] == sub_action
    assert actual_tags == expected_tags


def test_deprecated_actions_file_references_real_codeblocks():
    with open(DEPRECATED_ACTIONS_PATH, encoding='utf-8') as f:
        deprecated = json.load(f)
    assert set(deprecated) <= set(ACTION_DATA)


def test_game_values_and_literals_agree():
    assert set(action_literals.GAME_VALUE_NAME.__args__) == set(ACTIONDUMP.game_values)


def test_sound_and_potion_lookups_are_populated():
    assert ACTIONDUMP.sound_names_by_id and ACTIONDUMP.potion_names_by_id and ACTIONDUMP.particle_names_by_id


# --- Generated classes vs actiondump ---

def test_generated_classes_cover_all_current_actions():
    """Every non-deprecated action in the actiondump has a generated method (catches a stale action_classes.py)."""
    missing = []
    for codeblock_type, (class_name, _) in CODEBLOCK_LOOKUP.items():
        cls = getattr(action_classes, class_name)
        for action_name, action in ACTION_DATA[codeblock_type].items():
            names = get_method_name_and_aliases(codeblock_type, action_name)
            if names is None or action.is_deprecated:
                continue
            for method_name in [names[0], *names[1]]:
                if not hasattr(cls, method_name):
                    missing.append(f'{class_name}.{method_name} ({action_name!r})')
    assert not missing, missing


@pytest.mark.parametrize('codeblock_type,cls,method_name,func', generated_methods())
def test_generated_method_builds(capsys, codeblock_type, cls, method_name, func):
    """Every generated method produces a codeblock of the right type, for an action that exists, without warnings."""
    blocks = call_with_placeholders(func)
    first = blocks[0]
    assert first.type == codeblock_type
    assert first.action_name in ACTION_DATA[codeblock_type]
    for block in blocks:
        block.build()
    output = capsys.readouterr().out
    assert 'WARNING' not in output or 'deprecated' in output, output


@pytest.mark.parametrize('codeblock_type,aliases', CLASS_ALIASES.items())
def test_class_aliases(codeblock_type, aliases):
    cls = getattr(action_classes, CODEBLOCK_LOOKUP[codeblock_type][0])
    for alias in aliases:
        assert getattr(action_classes, alias) is cls


def test_exports():
    for name in action_classes.__all__:
        assert hasattr(action_classes, name)


@pytest.mark.parametrize('codeblock_type,action_name,expected', [
    ('set_var', '=', ('Assign', ['Equals', 'Set'])),
    ('if_var', '!=', ('NotEqual', [])),
    ('if_var', 'Legacy =', None),
    ('player_action', 'SendMessage', ('SendMessage', [])),
    ('player_action', ' SetBossBar ', ('SetBossBar', [])),  # whitespace-padded names map to the clean method name
    ('not_a_block', 'x', None),
])
def test_get_method_name_and_aliases(codeblock_type, action_name, expected):
    assert get_method_name_and_aliases(codeblock_type, action_name) == expected


@pytest.mark.parametrize('s,expected', [
    ('a (b) c', 'a (b) c'),
    ('a (b c', 'a b c'),
    ('a b) c', 'a b c'),
    (')(', ''),
])
def test_remove_unbalanced_parens(s, expected):
    assert remove_unbalanced_parens(s) == expected
