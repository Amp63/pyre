import pytest
from dfpyre import *
from dfpyre.core.actiondump import ACTION_DATA
from dfpyre.core.codeblock import CONDITIONAL_CODEBLOCKS
from helpers import arg_items, tag_options


def test_action_block_shape():
    block = PlayerAction.SendMessage('hi').build()
    assert {k: block[k] for k in ('id', 'block', 'action')} == {'id': 'block', 'block': 'player_action', 'action': 'SendMessage'}
    assert 'target' not in block
    assert 'attribute' not in block
    assert arg_items(block) == [{'item': {'version': 0, 'id': 'txt', 'data': {'name': 'hi'}}, 'slot': 0}]


def test_args_get_sequential_slots_and_nested_lists_flatten():
    block = PlayerAction.SendMessage(['a', ['b', ['c']], 'd']).build()
    items = arg_items(block)
    assert [i['slot'] for i in items] == [0, 1, 2, 3]
    assert [i['item']['data']['name'] for i in items] == ['a', 'b', 'c', 'd']


def test_none_args_are_dropped():
    block = PlayerAction.GiveItems(Item('stone'), None).build()
    assert len(arg_items(block)) == 1


def test_literals_are_converted():
    block = SetVariable.Assign('$i x', 5).build()
    assert [i['item']['id'] for i in arg_items(block)] == ['var', 'num']


@pytest.mark.parametrize('target', [t for t in Target if t != Target.SELECTION])
def test_target_is_written_for_non_default(target):
    assert PlayerAction.SendMessage('x', target=target).build()['target'] == target.get_string_value()


def test_target_only_on_target_blocks():
    # Target is meaningless for blocks such as set_var, even if a CodeBlock is given one
    cb = CodeBlock.new_action('set_var', '=', ('$i x', 1), {}, target=Target.ALL_PLAYERS)
    assert 'target' not in cb.build()


def test_default_tags_are_added():
    block = PlayerAction.SendMessage('x').build()
    expected = {t.name: t.default for t in ACTION_DATA['player_action']['SendMessage'].tags}
    assert tag_options(block) == expected


def test_tag_slots_match_actiondump():
    block = PlayerAction.SendMessage('x').build()
    expected_slots = {t.name: t.slot for t in ACTION_DATA['player_action']['SendMessage'].tags}
    actual_slots = {i['item']['data']['tag']: i['slot'] for i in block['args']['items'] if i['item']['id'] == 'bl_tag'}
    assert actual_slots == expected_slots


def test_tag_override():
    block = PlayerAction.SendMessage('x', alignment_mode='Centered').build()
    assert tag_options(block)['Alignment Mode'] == 'Centered'


def test_invalid_tag_option_warns_and_uses_default(capsys):
    block = CodeBlock.new_action('player_action', 'SendMessage', ('x',), {'Alignment Mode': 'Bogus'}).build()
    assert tag_options(block)['Alignment Mode'] == 'Regular'
    assert 'does not have the option "Bogus"' in capsys.readouterr().out


def test_unknown_tag_name_warns(capsys):
    CodeBlock.new_action('player_action', 'SendMessage', ('x',), {'Not A Tag': 'x'}).build()
    assert 'does not exist' in capsys.readouterr().out


def test_tags_given_to_tagless_action_warn(capsys):
    block = CodeBlock.new_action('player_action', 'GiveItems', (Item('stone'),), {'Foo': 'Bar'}).build()
    assert tag_options(block) == {}
    assert 'does not have any tags' in capsys.readouterr().out


def test_args_are_trimmed_to_fit_tags_in_27_slots():
    tag_count = len(ACTION_DATA['player_action']['SendMessage'].tags)
    block = PlayerAction.SendMessage([str(i) for i in range(40)]).build()
    assert len(block['args']['items']) == 27
    assert len(arg_items(block)) == 27 - tag_count
    assert len(tag_options(block)) == tag_count


def test_unrecognized_action_warns_with_suggestion(capsys):
    block = CodeBlock.new_action('player_action', 'SendMesage', ('x',), {}).build()
    assert 'Did you mean "SendMessage"' in capsys.readouterr().out
    assert block['action'] == 'SendMesage'
    assert [a['item']['data'] for a in arg_items(block)] == [{'name': 'x'}]
    assert tag_options(block) == {}


def test_unrecognized_name_suggestion_message(capsys):
    from dfpyre.core.codeblock import _warn_unrecognized_name
    _warn_unrecognized_name('player_action', 'SendMesage')
    assert 'Did you mean "SendMessage"' in capsys.readouterr().out
    _warn_unrecognized_name('player_action', 'zzzzzzzz')
    assert 'not recognized' in capsys.readouterr().out


def test_deprecated_action_warns(capsys):
    CodeBlock.new_action('player_action', 'NoKeepInv', (), {}).build()
    assert 'deprecated' in capsys.readouterr().out


def test_inverted_conditional():
    blocks = IfPlayer.IsSneaking(inverted=True, codeblocks=[])
    assert blocks[0].build()['attribute'] == 'NOT'
    assert 'attribute' not in IfPlayer.IsSneaking(codeblocks=[])[0].build()


def test_conditional_brackets():
    blocks = IfVariable.Equals('$i x', 1, codeblocks=[Control.Wait()])
    assert [b.build().get('direct') for b in blocks] == [None, 'open', None, 'close']
    assert blocks[1].build() == {'id': 'bracket', 'direct': 'open', 'type': 'norm', 'args': {'items': []}}
    assert blocks[3].build() == {'id': 'bracket', 'direct': 'close', 'type': 'norm', 'args': {'items': []}}


def test_repeat_uses_repeat_brackets():
    blocks = Repeat.Forever(codeblocks=[])
    assert [b.data.get('type') for b in blocks if b.type == 'bracket'] == ['repeat', 'repeat']


def test_else_block():
    blocks = Else([Control.Wait()])
    assert blocks[0].build()['block'] == 'else'
    assert [b.data.get('type') for b in blocks if b.type == 'bracket'] == ['norm', 'norm']


def test_select_object_subaction():
    block = SelectObject.PlayersCond(Item('diamond'), sub_action='HasItem', inverted=True).build()
    assert block['subAction'] == 'HasItem'
    assert block['attribute'] == 'NOT'


def test_subaction_tags_come_from_the_conditional():
    # IsNear (if_player) has a "Shape" tag: the select block should carry it
    block = SelectObject.PlayersCond(Location(), 5, sub_action='PIsNear').build()
    if_player_tags = {t.name for t in ACTION_DATA['if_player']['IsNear'].tags}
    assert if_player_tags and set(tag_options(block)) == if_player_tags


@pytest.mark.parametrize('block_type,action,expected_tag_action', [
    ('if_player', 'HasRoomForItem', 'PHasRoomForItem'),
    ('if_entity', 'IsNear', 'EIsNear'),
    ('if_var', 'ItemEquals', 'VItemEquals'),
    ('if_var', 'StringMatches', 'StringMatches'),
])
def test_condition_tag_items_use_sub_action_id(block_type, action, expected_tag_action):
    # Matches what DF stores (verified with CodeClient recordings)
    block = CodeBlock.new_conditional(block_type, action, (), {}, False).build()
    tag_items = [a['item']['data'] for a in block['args']['items'] if a['item']['id'] == 'bl_tag']
    assert tag_items
    assert all(t['action'] == expected_tag_action and t['block'] == block_type for t in tag_items)


def test_non_condition_tag_items_use_action_name():
    # Aliases on other blocks are legacy names, which DF doesn't use in tag items
    block = CodeBlock.new_action('set_var', 'ReplaceString', (), {}).build()  # Alias: "ReplaceText"
    tag_items = [a['item']['data'] for a in block['args']['items'] if a['item']['id'] == 'bl_tag']
    assert tag_items and all(t['action'] == 'ReplaceString' for t in tag_items)


@pytest.mark.parametrize('legacy,current', [('IsRiding', ' IsRiding '), ('ItemEquals', 'VItemEquals'), ('TextMatches', 'StringMatches')])
def test_legacy_sub_action_is_replaced(legacy, current, capsys):
    block = SelectObject.FilterCondition(sub_action=legacy).build()
    assert block['subAction'] == current
    assert f'Sub-action "{legacy}" is outdated, using "{current}" instead.' in capsys.readouterr().out


def test_repeat_do_while_sub_action():
    template = PlayerEvent.Join([Repeat.DoWhile('$i x', 5, sub_action='<', inverted=True, codeblocks=[Control.Wait()])])
    block = template.codeblocks[1].build()
    assert (block['action'], block['subAction'], block['attribute']) == ('DoWhile', '<', 'NOT')


@pytest.mark.parametrize('select_action,sub_action,tag_block', [
    ('FilterCondition', 'PIsNear', 'if_player'),
    ('EntitiesCond', 'EIsNear', 'if_entity'),
    ('PlayersCond', 'HasItem', 'if_player'),
])
def test_subaction_tag_items_use_subaction_key(select_action, sub_action, tag_block):
    # Matches what DF stores (verified with a place/scan round trip): the tag's "action" is the
    # sub-action key, and its "block" is the conditional block the sub-action comes from
    block = CodeBlock.new_subaction_block('select_obj', select_action, (), {}, sub_action, False).build()
    tag_items = [a['item']['data'] for a in block['args']['items'] if a['item']['id'] == 'bl_tag']
    assert tag_items
    assert all(t['action'] == sub_action and t['block'] == tag_block for t in tag_items)


def test_ls_cancel_event():
    block = PlayerEvent.Join(ls_cancel=True, codeblocks=[]).codeblocks[0].build()
    assert block['attribute'] == 'LS-CANCEL'


@pytest.mark.parametrize('factory,expected', [
    (lambda: PlayerAction.SendMessage('x'), 2),
    (lambda: IfVariable.Equals('$i x', 1, codeblocks=[])[0], 1),
    (lambda: Repeat.Forever(codeblocks=[])[0], 1),
    (lambda: Else([])[0], 1),
    (lambda: CodeBlock.new_bracket('open', 'norm'), 1),
    (lambda: CodeBlock.new_bracket('close', 'norm'), 2),
    (lambda: CallFunction('f'), 2),
])
def test_get_length(factory, expected):
    assert factory().get_length() == expected


def test_conditional_set_not_mutated():
    assert CONDITIONAL_CODEBLOCKS == {'if_player', 'if_var', 'if_game', 'if_entity'}


def test_repr():
    assert repr(PlayerAction.SendMessage('x')) == 'CodeBlock(player_action, SendMessage)'
    assert repr(CallFunction('f')) == 'CodeBlock(call_func, f)'
    assert repr(CodeBlock.new_else()) == 'CodeBlock(else)'
    assert repr(CodeBlock.new_bracket('open', 'norm')) == 'CodeBlock(bracket, norm, open)'
