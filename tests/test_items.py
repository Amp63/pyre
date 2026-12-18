import pytest
from dfpyre import *
from dfpyre.core.items import convert_literals, item_from_dict, _Tag
from dfpyre.util.util import PyreException


# --- Literal conversion ---

@pytest.mark.parametrize('value', [0, 5, -3, 2.5])
def test_convert_numbers(value):
    item = convert_literals(value)
    assert isinstance(item, Number) and item.value == value


@pytest.mark.parametrize('shorthand,scope,name', [
    ('$g x', 'unsaved', 'x'),
    ('$s my var', 'saved', 'my var'),
    ('$l x', 'local', 'x'),
    ('$i x', 'line', 'x'),
])
def test_convert_var_shorthand(shorthand, scope, name):
    item = convert_literals(shorthand)
    assert isinstance(item, Variable)
    assert (item.scope, item.name) == (scope, name)


@pytest.mark.parametrize('s', ['hello', '$x name', '$ix', '$i', '$i ', 'a $i x'])
def test_convert_plain_strings(s):
    item = convert_literals(s)
    assert isinstance(item, String) and item.value == s


def test_convert_passes_code_items_through():
    loc = Location(1, 2, 3)
    assert convert_literals(loc) is loc


# --- format() output shapes ---

def test_string_format():
    assert String('hi').format(3) == {'item': {'version': 0, 'id': 'txt', 'data': {'name': 'hi'}}, 'slot': 3}


def test_format_without_slot_omits_slot():
    assert 'slot' not in String('hi').format(None)


def test_text_format_converts_ampersand_codes():
    assert Text('&aHi').format(0)['item'] == {'version': 0, 'id': 'comp', 'data': {'name': '<green>Hi'}}
    assert Text('<red>already mm').value == '<red>already mm'


@pytest.mark.parametrize('value,expected', [(5, '5'), (2.5, '2.5'), ('%math(1+1)', '%math(1+1)')])
def test_number_format(value, expected):
    assert Number(value).format(0)['item']['data'] == {'name': expected}


def test_location_format():
    data = Location(1, 2, 3, 10, 20).format(0)['item']['data']
    assert data == {'isBlock': False, 'loc': {'x': 1.0, 'y': 2.0, 'z': 3.0, 'pitch': 10.0, 'yaw': 20.0}}
    assert all(isinstance(v, float) for v in data['loc'].values())


def test_variable_game_scope_alias():
    assert Variable('x', 'game').scope == 'unsaved'
    assert Variable('x').format(0)['item']['data'] == {'name': 'x', 'scope': 'unsaved'}


@pytest.mark.parametrize('name_or_id', ['Pling', 'block.note_block.pling', 'minecraft:block.note_block.pling'])
def test_sound_resolves_name_and_id(name_or_id):
    data = Sound(name_or_id, 2.0, 0.5).format(0)['item']['data']
    assert data == {'mappingVersion': 0, 'sound': 'minecraft:block.note_block.pling', 'pitch': 2.0, 'vol': 0.5}


def test_unknown_sound_warns(capsys):
    Sound('Definitely Not A Sound')
    assert 'not found' in capsys.readouterr().out


@pytest.mark.parametrize('name_or_id', ['Speed', 'speed', 'minecraft:speed'])
def test_potion_resolves_name_and_id(name_or_id):
    data = Potion(name_or_id, 100, 2).format(0)['item']['data']
    assert data == {'mappingVersion': 0, 'pot': 'minecraft:speed', 'dur': 100, 'amp': 2}


def test_unknown_potion_warns(capsys):
    Potion('Not A Potion')
    assert 'not found' in capsys.readouterr().out


def test_potion_repr():
    assert 'speed' in repr(Potion('Speed'))


def test_game_value_format_and_unknown_warning(capsys):
    assert GameValue('Location', 'Selection').format(0)['item']['data'] == {'type': 'Location', 'target': 'Selection'}
    assert capsys.readouterr().out == ''
    GameValue('Not A Game Value')
    assert 'not found' in capsys.readouterr().out


def test_vector_format():
    assert Vector(1, 2, 3).format(0)['item']['data'] == {'x': 1.0, 'y': 2.0, 'z': 3.0}


def test_parameter_format():
    p = Parameter('p', ParameterType.NUMBER, optional=True, default_value=5, description='d', note='n')
    assert p.format(0)['item']['data'] == {
        'name': 'p', 'type': 'num', 'plural': False, 'optional': True,
        'description': 'd', 'note': 'n',
        'default_value': {'version': 0, 'id': 'num', 'data': {'name': '5'}},
    }


@pytest.mark.parametrize('kwargs,message', [
    ({'optional': False}, 'optional is False'),
    ({'optional': True, 'plural': True}, 'plural is True'),
])
def test_parameter_invalid_default_value_warns_and_is_dropped(capsys, kwargs, message):
    p = Parameter('p', ParameterType.NUMBER, default_value=5, **kwargs)
    assert 'default_value' not in p.format(0)['item']['data']
    assert message in capsys.readouterr().out


@pytest.mark.parametrize('ptype', list(ParameterType))
def test_parameter_types_map_to_df_ids(ptype):
    assert Parameter('p', ptype).format(0)['item']['data']['type'] == ptype.get_string_value()


def test_item_format_and_slot():
    formatted = Item('diamond', 3).format(4)
    assert formatted == {'item': {'id': 'item', 'data': {'item': '{count:3,id:"minecraft:diamond"}'}}, 'slot': 4}


def test_item_set_tag_writes_public_bukkit_values():
    item = Item('stick')
    item.set_tag('num', 5)
    item.set_tag('str', 'hello')
    item.set_tag('dfnum', Number(2))
    item.set_tag('dfstr', String('x'))
    snbt = item.get_snbt()
    for expected in ['"hypercube:num":5.0', '"hypercube:str":"hello"', '"hypercube:dfnum":2.0', '"hypercube:dfstr":"x"']:
        assert expected in snbt


def test_item_first_set_tag_is_kept():
    item = Item('stick')
    item.set_tag('num', 5)
    assert '"hypercube:num":5.0' in item.get_snbt()


def test_item_set_tag_overwrites():
    item = Item('stick')
    item.set_tag('k', 'old')
    item.set_tag('k', 'new')
    assert item.get_tag('k') == 'new'


def test_item_get_tag():
    item = Item('stick')
    item.set_tag('num', 5)
    item.set_tag('str', 'hello')
    assert item.get_tag('num') == 5.0 and isinstance(item.get_tag('num'), float)
    assert item.get_tag('str') == 'hello' and isinstance(item.get_tag('str'), str)
    assert item.get_tag('missing') is None


def test_item_get_tag_missing():
    assert Item('stick').get_tag('missing') is None


def test_item_tags_survive_snbt_roundtrip():
    item = Item('stick')
    item.set_tag('num', 5)
    item.set_tag('str', 'hello')
    restored = Item.from_snbt(item.get_snbt())
    assert restored.get_tag('num') == 5.0 and restored.get_tag('str') == 'hello'


def test_item_remove_tag():
    item = Item('stick')
    item.set_tag('a', 'x')
    item.set_tag('b', 'y')
    item.remove_tag('a')
    assert item.get_tag('a') is None
    assert item.get_tag('b') == 'y'


# --- Particles ---

def test_particle_named_constructor():
    data = Particle.Dust(color=(255, 0, 0), size=1.5).particle_data
    assert data['particle'] == 'minecraft:dust'
    assert data['data']['rgb'] == 0xFF0000
    assert data['data']['size'] == 1.5


def test_particle_motion_and_cluster():
    data = Particle('cloud', amount=5, horizontal_spread=0.5, motion=(0, 1, 0)).particle_data
    assert data['cluster'] == {'amount': 5, 'horizontal': 0.5, 'vertical': 0.0}
    assert (data['data']['x'], data['data']['y'], data['data']['z']) == (0, 1, 0)


def test_every_named_particle_method_accepts_slot():
    from dfpyre.core.actiondump import ACTIONDUMP
    import re
    for entry in ACTIONDUMP.particle_data:
        method = getattr(Particle, re.sub(r'[^a-zA-Z0-9_]', '', entry.name))
        particle = method(slot=4)
        assert particle.slot == 4, entry.name
        assert particle.format(0)['slot'] == 4, entry.name


@pytest.mark.parametrize('color', ['#ff0000', 'ff0000'])
def test_particle_hex_color(color):
    assert Particle('dust', color=color).particle_data['data']['rgb'] == 0xFF0000


@pytest.mark.parametrize('material', ['stone', 'minecraft:stone', 'STONE'])
def test_particle_material_uses_bukkit_name(material):
    # DF stores materials as upper-case Bukkit names (verified with a place/scan recording)
    assert Particle.Block(material=material).particle_data['data']['material'] == 'STONE'


# --- Slots ---

def test_explicit_slot_overrides_position():
    assert String('x', slot=5).format(0)['slot'] == 5


def test_explicit_slot_zero_is_respected():
    assert String('x', slot=0).format(3)['slot'] == 0


def test_item_from_snbt_slot():
    snbt = Item('stone').get_snbt()
    assert Item.from_snbt(snbt).slot is None
    item = Item.from_snbt(snbt, slot=7)
    assert isinstance(item, Item) and item.slot == 7
    assert item.format(0)['slot'] == 7


# --- item_from_dict ---

ROUNDTRIP_ITEMS = [
    String('hi'), Text('<green>hi'), Number(5), Number(2.5), Number('%math(1+1)'),
    Location(1, 2, 3, 10, 20), Variable('x', 'saved'), Variable('y', 'line'),
    Sound('Pling', 2.0, 0.5), Potion('Speed', 100, 2), GameValue('Location', 'Selection'),
    Vector(1, 2, 3), Item('diamond', 3), Particle.Dust(color=(1, 2, 3)),
    Parameter('p', ParameterType.NUMBER, optional=True, default_value=5, description='d', note='n'),
    Parameter('q', ParameterType.TEXT, plural=True),
]

@pytest.mark.parametrize('item', ROUNDTRIP_ITEMS, ids=lambda i: type(i).__name__)
def test_item_from_dict_roundtrip(item):
    formatted = item.format(7)
    parsed = item_from_dict(formatted, preserve_item_slots=True)
    assert type(parsed) is type(item)
    assert parsed.format(0) == formatted


def test_item_from_dict_discards_slot_when_not_preserved():
    parsed = item_from_dict(String('x').format(7), preserve_item_slots=False)
    assert parsed.slot is None


@pytest.mark.parametrize('stored,expected', [('5', 5), ('5.0', 5), ('2.5', 2.5), ('-1', -1), ('%math(1+1)', '%math(1+1)')])
def test_item_from_dict_number_parsing(stored, expected):
    parsed = item_from_dict({'item': {'id': 'num', 'data': {'name': stored}}, 'slot': 0}, True)
    assert parsed.value == expected and type(parsed.value) is type(expected)


def test_item_from_dict_hint_is_ignored():
    assert item_from_dict({'item': {'id': 'hint', 'data': {'id': 'function'}}, 'slot': 25}, True) is None


def test_item_from_dict_variable_tag():
    data = {'option': 'x', 'tag': 'T', 'action': 'A', 'block': 'b', 'variable': {'name': 'v', 'scope': 'line'}}
    parsed = item_from_dict({'item': {'id': 'bl_tag', 'data': data}, 'slot': 26}, True)
    assert isinstance(parsed, _Tag) and parsed.tag_data == data


def test_item_from_dict_unknown_id_raises():
    with pytest.raises(PyreException):
        item_from_dict({'item': {'id': 'nonsense', 'data': {}}, 'slot': 0}, True)
