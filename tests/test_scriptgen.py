"""
The strongest check for scriptgen is a full round trip: a generated script must be valid Python,
and executing it must rebuild exactly the template it was generated from.
"""

import ast
import pytest
from dfpyre import *
from helpers import decode, normalize, TEMPLATE_CORPUS


def run_script(script: str) -> DFTemplate:
    """Execute a generated script (generated with assign_variable=True) and return the template it defines."""
    namespace = {}
    exec(script, namespace)
    templates = [v for v in namespace.values() if isinstance(v, DFTemplate)]
    assert len(templates) == 1
    return templates[0]


def roundtrip(template: DFTemplate, **flags) -> tuple[dict, dict]:
    code = template.build()
    script = DFTemplate.from_code(code).generate_script(assign_variable=True, **flags)
    return decode(code), decode(run_script(script))


FLAG_SETS = {
    'default': {},
    'no_shorthand': {'literal_shorthand': False},
    'var_shorthand': {'var_shorthand': True},
    'preserve_slots': {'preserve_slots': True},
    'indent_2': {'indent_size': 2},
}


CORPUS_PARAMS = [pytest.param(name, flag_name) for name in TEMPLATE_CORPUS for flag_name in FLAG_SETS]


@pytest.mark.parametrize('name,flag_name', CORPUS_PARAMS)
def test_corpus_roundtrip(name, flag_name):
    flags = FLAG_SETS[flag_name]
    original, regenerated = roundtrip(TEMPLATE_CORPUS[name](), **flags)
    assert regenerated == original


def test_existing_template_roundtrip():
    from test_basic import TEMPLATE_CODE
    script = DFTemplate.from_code(TEMPLATE_CODE).generate_script(assign_variable=True)
    assert normalize(decode(run_script(script))) == normalize(decode(TEMPLATE_CODE))


def test_generate_script_does_not_mutate_template():
    from test_basic import TEMPLATE_CODE
    t = DFTemplate.from_code(TEMPLATE_CODE)
    before = decode(t)
    t.generate_script()
    assert decode(t) == before


@pytest.mark.parametrize('name', TEMPLATE_CORPUS)
def test_generated_script_is_valid_python(name):
    script = DFTemplate.from_code(TEMPLATE_CORPUS[name]().build()).generate_script()
    ast.parse(script)


# --- Flags ---

def _script(**flags) -> str:
    t = PlayerEvent.Join([SetVariable.Assign('$i x', 5), PlayerAction.SendMessage('hi')])
    return DFTemplate.from_code(t.build()).generate_script(**flags)


def test_flag_include_import():
    assert _script().startswith('from dfpyre import *')
    assert 'import' not in _script(include_import=False)


def test_flag_assign_variable():
    assert 'event_Join = PlayerEvent.Join(' in _script(assign_variable=True)
    assert '=' not in _script(assign_variable=False).split('\n')[2].split('(')[0]


def test_flag_build_and_send():
    assert _script(build_and_send=True).endswith('.build_and_send()')
    assert not _script().endswith('.build_and_send()')


def test_flag_literal_shorthand():
    assert "PlayerAction.SendMessage('hi')" in _script()
    assert "PlayerAction.SendMessage(String('hi'))" in _script(literal_shorthand=False)
    assert 'Number(5)' in _script(literal_shorthand=False)


def test_flag_var_shorthand():
    assert "SetVariable.Assign('$i x', 5)" in _script(var_shorthand=True)
    assert "SetVariable.Assign(Variable('x', 'line'), 5)" in _script()


def test_flag_indent_size():
    lines = _script(indent_size=3, include_import=False).splitlines()
    assert lines[1].startswith('   S') and not lines[1].startswith('    ')


def test_flag_preserve_slots():
    assert 'slot=0' in _script(preserve_slots=True, literal_shorthand=False)
    assert 'slot=' not in _script()


def test_preserve_slots_for_item_with_nbt():
    named_item = Item('stone', slot=5)
    named_item.set_name('hello')
    t = PlayerEvent.Join([PlayerAction.GiveItems(Item('dirt', slot=0), named_item)])
    script = DFTemplate.from_code(t.build()).generate_script(preserve_slots=True)
    assert '.from_snbt(' in script and 'slot=5' in script
    original, regenerated = roundtrip(t, preserve_slots=True)
    assert regenerated == original


def test_assigned_variable_name_is_valid_identifier():
    script = DFTemplate.from_code(Function('my cool-func!').build()).generate_script(assign_variable=True, include_import=False)
    assert script.split(' = ')[0].isidentifier()


# --- Plural and optional arguments ---

@pytest.mark.parametrize('block,expected_line', [
    (lambda: SetVariable.CreateList('$i l', [1, 2, 3]), "SetVariable.CreateList(Variable('l', 'line'), [1, 2, 3])"),
    (lambda: PlayerAction.SendMessage(['a', 'b', Text('c')]), "PlayerAction.SendMessage(['a', 'b', Text('c')])"),
    (lambda: PlayerAction.GiveItems([Item('stone'), Item('dirt')], 5), "PlayerAction.GiveItems([Item('stone'), Item('dirt')], 5)"),
    (lambda: PlayerAction.GiveItems(Item('stone'), 5), "PlayerAction.GiveItems(Item('stone'), 5)"),
    (lambda: SetVariable.Add('$i sum', ['$i a', '$i b', 3]), "SetVariable.Add(Variable('sum', 'line'), [Variable('a', 'line'), Variable('b', 'line'), 3])"),
    (lambda: PlayerAction.SendMessage(), "PlayerAction.SendMessage()"),
], ids=['create_list', 'send_message', 'give_items_with_amount', 'single_plural_item', 'variables_in_number_slots', 'empty'])
def test_plural_arguments(block, expected_line):
    template = PlayerEvent.Join([block()])
    script = DFTemplate.from_code(template.build()).generate_script(include_import=False)
    assert script.splitlines()[1].strip() == expected_line
    original, regenerated = roundtrip(template)
    assert regenerated == original


def test_skipped_optional_argument():
    # The first SetBossBar parameter is an optional title, so a lone number should skip it
    template = PlayerEvent.Join([PlayerAction.SetBossBar(None, 5)])
    script = DFTemplate.from_code(template.build()).generate_script(include_import=False)
    assert 'PlayerAction.SetBossBar(None, 5' in script.splitlines()[1]
    original, regenerated = roundtrip(template)
    assert regenerated == original


def test_more_items_than_parameters():
    template = PlayerEvent.Join([CodeBlock.new_action('control', 'Wait', (1, 2, 3), {})])
    original, regenerated = roundtrip(template)
    assert regenerated == original


def _actions_with_arguments():
    from dfpyre.core.actiondump import ACTION_DATA
    from dfpyre.gen.action_gen_data import CODEBLOCK_LOOKUP, TEMPLATE_OVERRIDES, get_method_name_and_aliases
    params = []
    for codeblock_type in CODEBLOCK_LOOKUP:
        if codeblock_type in {'event', 'entity_event', 'game_event'}:
            continue
        for action_name, action in ACTION_DATA[codeblock_type].items():
            if action.is_deprecated or not action.arguments or get_method_name_and_aliases(codeblock_type, action_name) is None:
                continue
            if action_name in (TEMPLATE_OVERRIDES.get(codeblock_type) or {}):
                continue
            params.append(pytest.param(codeblock_type, action_name, id=f'{codeblock_type}:{action_name}'))
    return params


@pytest.mark.parametrize('codeblock_type,action_name', _actions_with_arguments())
def test_any_chest_contents_roundtrip(codeblock_type, action_name):
    """However items get split between parameters, the rebuilt chest must be identical."""
    chest = (Item('stone'), Number(1), String('a'), Variable('v', 'line'), Location(1, 2, 3), Number(2), Item('dirt'))
    codeblock = CodeBlock.new_action(codeblock_type, action_name, chest, {})
    if codeblock_type in {'if_player', 'if_var', 'if_game', 'if_entity', 'repeat'}:
        codeblocks = [codeblock, CodeBlock.new_bracket('open', 'repeat' if codeblock_type == 'repeat' else 'norm'),
                      CodeBlock.new_bracket('close', 'repeat' if codeblock_type == 'repeat' else 'norm')]
    else:
        codeblocks = [codeblock]
    original, regenerated = roundtrip(PlayerEvent.Join(codeblocks))
    assert regenerated == original


# --- Escaping and literals ---

@pytest.mark.parametrize('value', ['C:\\temp\\new', 'ends with \\', '\\\\double', "mixed \\ ' \n"])
def test_backslash_roundtrip(value):
    original, regenerated = roundtrip(PlayerEvent.Join([
        PlayerAction.SendMessage(value),
        PlayerAction.SendMessage(Text(value)),
        SetVariable.Assign(Variable(value), 1),
    ]))
    assert regenerated == original


def test_minimessage_escape_roundtrip():
    original, regenerated = roundtrip(PlayerEvent.Join([PlayerAction.SendMessage(Text('\\<red>not a tag'))]))
    assert regenerated == original


@pytest.mark.parametrize('value', ['$i foo', '$g foo', '$s foo', '$l foo'])
def test_string_resembling_var_shorthand_roundtrip(value):
    template = PlayerEvent.Join([PlayerAction.SendMessage(String(value))])
    script = DFTemplate.from_code(template.build()).generate_script(include_import=False)
    assert f"String('{value}')" in script
    original, regenerated = roundtrip(template)
    assert regenerated == original


def test_plain_strings_still_use_shorthand():
    script = DFTemplate.from_code(PlayerEvent.Join([PlayerAction.SendMessage('$x not shorthand')]).build()).generate_script()
    assert "PlayerAction.SendMessage('$x not shorthand')" in script


# --- Particles ---

@pytest.mark.parametrize('flag_name', ['default', 'preserve_slots'])
def test_particle_motion_roundtrip(flag_name):
    particle = Particle.Cloud(amount=5, horizontal_spread=0.5, motion=(0, 1, 0), motion_variation=20)
    original, regenerated = roundtrip(PlayerEvent.Join([PlayerAction.Particle(particle, Location(1, 2, 3))]), **FLAG_SETS[flag_name])
    assert regenerated == original


def test_particle_motion_is_written():
    particle = Particle.Cloud(motion=(0, 1, 0))
    script = DFTemplate.from_code(PlayerEvent.Join([PlayerAction.Particle(particle, Location())]).build()).generate_script()
    assert 'motion=(0, 1, 0)' in script


def test_particle_with_slot_uses_named_method():
    template = PlayerEvent.Join([PlayerAction.Particle(Particle.Dust(color=(255, 0, 0)), Location())])
    script = DFTemplate.from_code(template.build()).generate_script(preserve_slots=True)
    assert 'Particle.Dust(' in script and 'slot=0)' in script


# --- Sub-actions ---

def _all_subactions():
    from dfpyre.core.actiondump import SUBACTION_LOOKUP
    return list(SUBACTION_LOOKUP)


@pytest.mark.parametrize('sub_action', _all_subactions())
def test_subaction_roundtrip(sub_action):
    original, regenerated = roundtrip(PlayerEvent.Join([SelectObject.FilterCondition(sub_action=sub_action)]))
    assert regenerated == original


@pytest.mark.parametrize('sub_action', ['PIsNear', 'EIsNear'])
def test_prefixed_subaction_default_tags_are_omitted(sub_action):
    template = PlayerEvent.Join([SelectObject.FilterCondition(sub_action=sub_action)])
    script = DFTemplate.from_code(template.build()).generate_script(include_import=False)
    assert script.splitlines()[1].strip() == f"SelectObject.FilterCondition(sub_action='{sub_action}')"


def test_prefixed_subaction_changed_tag():
    # MobsCond is deprecated, so it is written with CodeBlock and passes tags as a dict
    template = PlayerEvent.Join([CodeBlock.new_subaction_block('select_obj', 'MobsCond', (Location(), 5), {'Shape': 'Cube'}, 'EIsNear', False)])
    script = DFTemplate.from_code(template.build()).generate_script(include_import=False)
    assert "{'Shape': 'Cube'}, 'EIsNear', False)" in script
    original, regenerated = roundtrip(template)
    assert regenerated == original


# --- Actions without a generated method ---

def _actions_without_methods():
    from dfpyre.core.actiondump import ACTION_DATA
    from dfpyre.gen.action_gen_data import get_method_name_and_aliases
    params = []
    for codeblock_type, actions in ACTION_DATA.items():
        if codeblock_type in {'else', 'event', 'entity_event', 'game_event', 'func', 'process', 'call_func', 'start_process'}:
            continue
        for action_name, action in actions.items():
            if action.is_deprecated or get_method_name_and_aliases(codeblock_type, action_name) is None:
                params.append(pytest.param(codeblock_type, action_name, id=f'{codeblock_type}:{action_name}'))
    return params


@pytest.mark.parametrize('codeblock_type,action_name', _actions_without_methods())
def test_action_without_method_roundtrip(codeblock_type, action_name):
    chest = (Item('stone'), Number(1), String('a'), Variable('v', 'line'))
    if codeblock_type in {'if_player', 'if_var', 'if_game', 'if_entity'}:
        codeblocks = [
            CodeBlock.new_conditional(codeblock_type, action_name, chest, {}, False),
            CodeBlock.new_bracket('open', 'norm'),
            PlayerAction.SendMessage('inside'),
            CodeBlock.new_bracket('close', 'norm'),
        ]
    else:
        codeblocks = [CodeBlock.new_action(codeblock_type, action_name, chest, {})]
    template = PlayerEvent.Join(codeblocks)
    assert 'CodeBlock.new_' in DFTemplate.from_code(template.build()).generate_script()
    original, regenerated = roundtrip(template)
    assert regenerated == original


def test_deprecated_action_uses_codeblock():
    template = PlayerEvent.Join([CodeBlock.new_action('player_action', 'NoKeepInv', (), {})])
    script = DFTemplate.from_code(template.build()).generate_script(include_import=False)
    assert script.splitlines()[1].strip() == "CodeBlock.new_action('player_action', 'NoKeepInv', (), {})"


def test_deprecated_action_with_tags_and_target():
    template = PlayerEvent.Join([
        CodeBlock.new_action('player_action', 'BossBar', (), {'Bar Slot': 'Slot 2'}, target=Target.ALL_PLAYERS)
    ])
    script = DFTemplate.from_code(template.build()).generate_script(include_import=False)
    assert "{'Bar Slot': 'Slot 2'}, target=Target.ALL_PLAYERS)" in script
    original, regenerated = roundtrip(template)
    assert regenerated == original


def test_deprecated_subaction_block():
    template = PlayerEvent.Join([CodeBlock.new_subaction_block('select_obj', 'MobsCond', (Item('zombie_spawn_egg'),), {}, 'IsType', True)])
    original, regenerated = roundtrip(template)
    assert regenerated == original


def test_deprecated_conditional_nesting():
    template = PlayerEvent.Join([
        CodeBlock.new_conditional('if_player', 'IsHoldingOff', (Item('stone'),), {}, True, Target.DEFAULT),
        CodeBlock.new_bracket('open', 'norm'),
            PlayerAction.SendMessage('inside'),
            IfVariable.Equals('$i a', 1, codeblocks=[
                CodeBlock.new_conditional('if_var', 'Legacy =', ('$i x', 1), {}, False),
                CodeBlock.new_bracket('open', 'norm'),
                CodeBlock.new_bracket('close', 'norm'),
            ]),
        CodeBlock.new_bracket('close', 'norm'),
        Else([Control.Wait()]),
        PlayerAction.SendMessage('after'),
    ])
    script = DFTemplate.from_code(template.build()).generate_script(include_import=False)
    ast.parse(script)
    original, regenerated = roundtrip(template)
    assert regenerated == original


# --- Known bugs ---

@pytest.mark.parametrize('particle', [
    lambda: Particle.DragonBreath(power=2.0),
    lambda: Particle.Geyser(water_blocks=3),
    lambda: Particle.GeyserBase(water_blocks=3, burst_impulse=2.5),
    lambda: Particle.Block(material='stone'),
], ids=['power', 'water_blocks', 'burst_impulse', 'material'])
def test_particle_extra_fields_roundtrip(particle):
    original, regenerated = roundtrip(PlayerEvent.Join([PlayerAction.Particle(particle(), Location())]))
    assert regenerated == original


@pytest.mark.parametrize('codeblock', [
    lambda: SelectObject.PlayersCond(Item('stone'), sub_action='HasItem', tags={'Check Mode': 'Has All Items'}),
    lambda: SelectObject.EntitiesCond(sub_action='EIsNear', tags={'Shape': 'Cube'}),
    lambda: SelectObject.FilterCondition(sub_action='PIsNear', tags={'Shape': 'Cube'}),
    lambda: Repeat.While('$i x', 'abc', sub_action='StartsWith', tags={'Ignore Case': 'True'}, codeblocks=[Control.Wait()]),
], ids=['PlayersCond', 'EntitiesCond', 'FilterCondition', 'RepeatWhile'])
def test_subaction_method_with_changed_tag_roundtrip(codeblock):
    original, regenerated = roundtrip(PlayerEvent.Join([codeblock()]))
    assert regenerated == original
    assert 'tags={' in DFTemplate.from_code(PlayerEvent.Join([codeblock()]).build()).generate_script()
