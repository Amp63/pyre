import json
import pytest
from dfpyre import *
from dfpyre.core import items as items_module
from dfpyre.util.util import df_encode, PyreException
from helpers import decode, normalize, arg_items, block_skeleton, TEMPLATE_CORPUS


# --- Building ---

def test_build_structure():
    t = PlayerEvent.Join([
        IfVariable.Equals('$i x', 1, codeblocks=[Control.Wait()]),
        Else([Control.Wait()]),
        Repeat.Forever(codeblocks=[]),
    ])
    assert block_skeleton(t) == [
        'event:Join',
        'if_var:=', '{n', 'control:Wait', '}n',
        'else:else', '{n', 'control:Wait', '}n',
        'repeat:Forever', '{r', '}r',
    ]
    assert [b.get('block', b['id']) for b in decode(t)['blocks']] == [
        'event', 'if_var', 'bracket', 'control', 'bracket', 'else', 'bracket', 'control', 'bracket',
        'repeat', 'bracket', 'bracket',
    ]


def test_build_output_is_compact_json():
    from dfpyre.util.util import df_decode
    raw = df_decode(PlayerEvent.Join([]).build())
    assert ' ' not in raw
    assert json.loads(raw) == {'blocks': [{'id': 'block', 'block': 'event', 'action': 'Join', 'args': {'items': []}}]}


def test_function_block():
    t = Function('my func', Parameter('p', ParameterType.NUMBER), is_hidden='True', codeblocks=[])
    block = decode(t)['blocks'][0]
    assert block['block'] == 'func' and block['data'] == 'my func'
    assert arg_items(block)[0]['item']['id'] == 'pn_el'


def test_build_warns_when_not_starting_with_starter(capsys):
    DFTemplate([PlayerAction.SendMessage('x')]).build()
    assert 'does not start with an event' in capsys.readouterr().out


def test_build_does_not_warn_for_valid_template(capsys):
    for factory in TEMPLATE_CORPUS.values():
        factory().build()
    assert 'WARNING' not in capsys.readouterr().out


# --- Template names ---

@pytest.mark.parametrize('template,name', [
    (lambda: PlayerEvent.Join([]), 'event_Join'),
    (lambda: Function('my func'), 'my func'),
    (lambda: Function(''), 'Unnamed Template'),
    (lambda: Process('proc'), 'proc'),
])
def test_template_name(template, name):
    t = template()
    assert t.get_template_name() == name
    assert name in repr(t)


# --- from_code ---

@pytest.mark.parametrize('name', TEMPLATE_CORPUS)
def test_from_code_roundtrip(name):
    original = TEMPLATE_CORPUS[name]().build()
    assert decode(DFTemplate.from_code(original)) == decode(original)


def test_from_code_matches_diamondfire_export():
    # TEMPLATE_CODE was exported from DiamondFire, so this checks pyre against real server output
    from test_basic import TEMPLATE_CODE
    assert normalize(decode(DFTemplate.from_code(TEMPLATE_CODE))) == normalize(decode(TEMPLATE_CODE))


def test_from_code_without_preserved_slots_compacts_items():
    blocks = {'blocks': [
        {'id': 'block', 'block': 'event', 'action': 'Join', 'args': {'items': []}},
        {'id': 'block', 'block': 'player_action', 'action': 'GiveItems', 'args': {'items': [
            {'item': {'id': 'item', 'data': {'item': '{count:1,id:"minecraft:stone"}'}}, 'slot': 5},
            {'item': {'id': 'item', 'data': {'item': '{count:1,id:"minecraft:dirt"}'}}, 'slot': 9},
        ]}},
    ]}
    code = df_encode(json.dumps(blocks))
    assert [i['slot'] for i in arg_items(decode(DFTemplate.from_code(code, preserve_item_slots=True))['blocks'][1])] == [5, 9]
    assert [i['slot'] for i in arg_items(decode(DFTemplate.from_code(code, preserve_item_slots=False))['blocks'][1])] == [0, 1]


def test_from_code_reads_tags_into_codeblock():
    code = PlayerEvent.Join([PlayerAction.SendMessage('x', alignment_mode='Centered')]).build()
    assert DFTemplate.from_code(code).codeblocks[1].tags['Alignment Mode'] == 'Centered'


def test_from_code_ignores_hints():
    blocks = {'blocks': [
        {'id': 'block', 'block': 'func', 'data': 'f', 'args': {'items': [
            {'item': {'id': 'hint', 'data': {'id': 'function'}}, 'slot': 25},
        ]}},
    ]}
    t = DFTemplate.from_code(df_encode(json.dumps(blocks)))
    assert t.codeblocks[0].args == []


@pytest.mark.xfail(strict=True, reason='from_code reuses the previous block_args when a block has no "args" key')
def test_from_code_block_without_args_key():
    blocks = {'blocks': [
        {'id': 'block', 'block': 'event', 'action': 'Join', 'args': {'items': []}},
        {'id': 'block', 'block': 'player_action', 'action': 'SendMessage', 'args': {'items': [
            {'item': {'id': 'txt', 'data': {'name': 'hello'}}, 'slot': 0},
        ]}},
        {'id': 'block', 'block': 'player_action', 'action': 'SendMessage'},
    ]}
    t = DFTemplate.from_code(df_encode(json.dumps(blocks)))
    assert t.codeblocks[2].args == []


def test_from_code_unknown_item_raises():
    blocks = {'blocks': [
        {'id': 'block', 'block': 'event', 'action': 'Join', 'args': {'items': [
            {'item': {'id': 'mystery', 'data': {}}, 'slot': 0},
        ]}},
    ]}
    with pytest.raises(PyreException):
        DFTemplate.from_code(df_encode(json.dumps(blocks)))


# --- insert ---

def _messages(t: DFTemplate) -> list[str]:
    return [cb.args[0].value for cb in t.codeblocks[1:]]


def _base():
    return PlayerEvent.Join([PlayerAction.SendMessage('a'), PlayerAction.SendMessage('b')])


def test_insert_single_at_end():
    assert _messages(_base().insert(PlayerAction.SendMessage('x'))) == ['a', 'b', 'x']


def test_insert_single_at_index():
    assert _messages(_base().insert(PlayerAction.SendMessage('x'), 1)) == ['x', 'a', 'b']


def test_insert_list_at_end_flattens():
    t = _base().insert([PlayerAction.SendMessage('x'), [PlayerAction.SendMessage('y')]])
    assert _messages(t) == ['a', 'b', 'x', 'y']


def test_insert_list_at_index():
    t = _base().insert([PlayerAction.SendMessage('x')], 1)
    assert _messages(t) == ['x', 'a', 'b']


def test_insert_multiple_at_index():
    t = _base().insert([PlayerAction.SendMessage('x'), PlayerAction.SendMessage('y')], 2)
    assert _messages(t) == ['a', 'x', 'y', 'b']


def test_insert_list_longer_than_remaining_blocks():
    t = _base().insert([PlayerAction.SendMessage(str(i)) for i in range(5)], 2)
    assert _messages(t) == ['a', '0', '1', '2', '3', '4', 'b']


@pytest.mark.parametrize('index', [1, 2, 3, -2])
def test_insert_list_matches_single_insert(index):
    single = _base().insert(PlayerAction.SendMessage('x'), index)
    as_list = _base().insert([PlayerAction.SendMessage('x')], index)
    assert _messages(as_list) == _messages(single)


def test_insert_brackets_at_index():
    t = PlayerEvent.Join([
        IfVariable.Equals('$i x', 1, codeblocks=[PlayerAction.SendMessage('in')]),
        PlayerAction.SendMessage('after'),
    ])
    t.insert(Repeat.Forever(codeblocks=[PlayerAction.SendMessage('loop')]), 3)
    assert block_skeleton(t) == [
        'event:Join',
        'if_var:=', '{n',
        'repeat:Forever', '{r', 'player_action:SendMessage', '}r',
        'player_action:SendMessage', '}n',
        'player_action:SendMessage',
    ]
    assert [cb.args[0].value for cb in t.codeblocks if cb.type == 'player_action'] == ['loop', 'in', 'after']


def test_insert_returns_self():
    t = _base()
    assert t.insert(PlayerAction.SendMessage('x')) is t


def test_insert_rejects_bad_types():
    t = _base()
    with pytest.raises(PyreException):
        t.insert('not a codeblock')


# --- Template item ---

def _template_data(t: DFTemplate) -> dict:
    custom_data = t.generate_template_item().get_component('minecraft:custom_data')
    return json.loads(custom_data['PublicBukkitValues']['hypercube:codetemplatedata'].get_string())


def test_template_item_contains_code():
    t = Function('f', codeblocks=[PlayerAction.SendMessage('x')], author='me')
    data = _template_data(t)
    assert data['author'] == 'me' and data['name'] == 'f' and data['version'] == 1
    assert decode(data['code']) == decode(t)


@pytest.mark.xfail(strict=True, raises=json.JSONDecodeError, reason='codetemplatedata is built with an f-string, so quotes in the name/author produce invalid JSON')
@pytest.mark.parametrize('name', ['say "hi"', 'back\\slash'])
def test_template_item_escapes_name(name):
    assert _template_data(Function(name))['name'] == name


# --- Sending (CodeClient is mocked) ---

class FakeWebSocket:
    sent: list[str] = []
    fail_with: Exception | None = None

    def connect(self, url):
        if FakeWebSocket.fail_with is not None:
            raise FakeWebSocket.fail_with
        self.url = url

    def send(self, message):
        FakeWebSocket.sent.append(message)

    def close(self):
        pass


@pytest.fixture
def fake_ws(monkeypatch):
    FakeWebSocket.sent = []
    FakeWebSocket.fail_with = None
    monkeypatch.setattr(items_module.websocket, 'WebSocket', FakeWebSocket)
    return FakeWebSocket


def test_send_gives_template_item(fake_ws):
    t = Function('f', codeblocks=[PlayerAction.SendMessage('x')])
    assert t.build_and_send() == 0
    assert len(fake_ws.sent) == 1
    command = fake_ws.sent[0]
    assert command.startswith('give {')
    assert 'yellow_shulker_box' in command and 'hypercube:codetemplatedata' in command


@pytest.mark.parametrize('error,code', [(ConnectionRefusedError(), 1), (OSError('boom'), 2)])
def test_send_reports_connection_errors(fake_ws, error, code):
    fake_ws.fail_with = error
    assert Item('stone').send_to_minecraft() == code
