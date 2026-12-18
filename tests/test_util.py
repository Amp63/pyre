import base64
import gzip
import pytest
from dfpyre.util.util import (
    df_encode, df_decode, flatten, is_number, to_valid_identifier, to_valid_identifier_noparen,
    add_minecraft_prefix, strip_minecraft_prefix, deprecated
)
from dfpyre.util.style import is_ampersand_coded, ampersand_to_minimessage


@pytest.mark.parametrize('s', ['', '{"blocks":[]}', 'ünïcødé ✓ 🔥', 'a' * 100_000])
def test_encode_decode_roundtrip(s):
    assert df_decode(df_encode(s)) == s


def test_encoding_is_gzip_base64():
    # DiamondFire / CodeClient expect standard base64 of gzip data (codes start with "H4sI")
    code = df_encode('{"blocks":[]}')
    assert code.startswith('H4sI')
    assert gzip.decompress(base64.b64decode(code)) == b'{"blocks":[]}'


def test_flatten():
    assert list(flatten([1, [2, [3, (4, 5)]], 'ab', [b'cd']])) == [1, 2, 3, 4, 5, 'ab', b'cd']
    assert list(flatten([])) == []


@pytest.mark.parametrize('s,expected', [
    ('5', True), ('-5', True), ('5.25', True), ('.5', True), ('-0.5', True),
    ('', False), ('abc', False), ('5.', False), ('1e5', False), ('%math(1+1)', False), ('5 ', False),
])
def test_is_number(s, expected):
    assert is_number(s) is expected


@pytest.mark.parametrize('s,expected', [
    ('hello world', 'hello_world'),
    ('Alignment Mode', 'Alignment_Mode'),
    ('  lots   of\tspace ', 'lots_of_space'),
    ('a-b/c', 'abc'),
    ('3d', '_3d'),
    ('class', 'class_'),
    ('', '_'),
])
def test_to_valid_identifier(s, expected):
    result = to_valid_identifier(s)
    assert result == expected
    assert result.isidentifier()


@pytest.mark.parametrize('s', ['!!!', '___', '()'])
def test_to_valid_identifier_all_invalid_chars(s):
    assert to_valid_identifier(s) == '_'


def test_to_valid_identifier_noparen():
    assert to_valid_identifier_noparen('Location (optional)') == 'Location'


def test_minecraft_prefix():
    assert add_minecraft_prefix('stone') == 'minecraft:stone'
    assert add_minecraft_prefix('minecraft:stone') == 'minecraft:stone'
    assert strip_minecraft_prefix('minecraft:stone') == 'stone'
    assert strip_minecraft_prefix('stone') == 'stone'


def test_deprecated_decorator_warns_and_passes_through():
    @deprecated('Use bar instead')
    def foo(x):
        return x * 2

    with pytest.warns(DeprecationWarning, match='Use bar instead'):
        assert foo(2) == 4
    assert foo.__name__ == 'foo'


def test_ampersand_detection():
    assert is_ampersand_coded('&aGreen')
    assert not is_ampersand_coded('plain text')


def test_ampersand_to_minimessage():
    assert ampersand_to_minimessage('&aGreen') == '<green>Green'
    assert ampersand_to_minimessage('&lBold') == '<bold>Bold'


def test_write_generated_code_refuses_invalid_code(tmp_path):
    from dfpyre.gen.gen_data import write_generated_code
    path = str(tmp_path / 'generated.py')
    write_generated_code(path, 'x = 1\n')
    with pytest.raises(SyntaxError, match=r'was not written.*line 2: def f\(a=1, b\):'):
        write_generated_code(path, 'x = 1\ndef f(a=1, b):\n    pass\n')
    with open(path) as f:
        assert f.read() == 'x = 1\n'
