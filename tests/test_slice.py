import pytest
from dfpyre import *
from dfpyre.tool.slice import get_template_length, find_closing_bracket
from helpers import decode


def bracket_depths_ok(codeblocks: list[CodeBlock]) -> bool:
    depth = 0
    for cb in codeblocks:
        if cb.type == 'bracket':
            depth += 1 if cb.data['direct'] == 'open' else -1
            if depth < 0:
                return False
    return depth == 0


def describe(cb: CodeBlock) -> str:
    return f'{cb!r}{cb.args!r}{cb.data!r}'


def inline_calls(templates: list[DFTemplate]) -> list[str]:
    """
    Expand every call to an extracted function in place, giving the order in which the sliced
    templates actually execute. For a correct slice this equals the original template body.
    """
    functions = {t.codeblocks[0].data['data']: t.codeblocks[1:] for t in templates[1:]}

    def expand(codeblocks):
        out = []
        for cb in codeblocks:
            if cb.type == 'call_func' and cb.data['data'] in functions:
                out.extend(expand(functions[cb.data['data']]))
            else:
                out.append(describe(cb))
        return out

    return expand(templates[0].codeblocks[1:])


def big_template() -> DFTemplate:
    return PlayerEvent.Join(
        [PlayerAction.SendMessage(f'm{i}') for i in range(20)] + [
            IfVariable.Equals('$g a', 1, codeblocks=[PlayerAction.SendMessage(f'in{i}') for i in range(10)]),
            Else([PlayerAction.SendMessage('else')]),
            Repeat.Multiple('$g j', 3, codeblocks=[SetVariable.Assign('$g a', '$g j')]),
        ] + [PlayerAction.SendMessage(f'n{i}') for i in range(15)]
    )


def test_template_length():
    t = PlayerEvent.Join([
        PlayerAction.SendMessage('x'),                 # 2
        IfVariable.Equals('$i x', 1, codeblocks=[]),   # 1 + 1 (open) + 2 (close)
    ])
    assert get_template_length(t.codeblocks) == 2 + 2 + 4


def test_find_closing_bracket():
    t = PlayerEvent.Join([IfVariable.Equals('$i x', 1, codeblocks=[IfVariable.Equals('$i y', 2, codeblocks=[])])])
    # [event, if, open, if, open, close, close]
    assert find_closing_bracket(t.codeblocks, 3) == 6
    assert find_closing_bracket(t.codeblocks, 5) == 5
    assert find_closing_bracket(t.codeblocks[:6], 3) == -1


def test_short_template_is_not_sliced():
    t = PlayerEvent.Join([PlayerAction.SendMessage('x')])
    sliced = t.slice(50)
    assert len(sliced) == 1 and decode(sliced[0]) == decode(t)


@pytest.mark.parametrize('target', [20, 30, 50, 80])
def test_slice_invariants(target):
    t = big_template()
    original_blocks = list(t.codeblocks)
    sliced = t.slice(target)

    assert len(sliced) > 1
    assert t.codeblocks == original_blocks, 'slicing must not mutate the original template'
    for part in sliced:
        assert get_template_length(part.codeblocks) <= target
        assert bracket_depths_ok(part.codeblocks)
        part.build()

    # The first template keeps the original event; the rest are hidden functions
    assert sliced[0].codeblocks[0].type == 'event'
    function_names = set()
    for part in sliced[1:]:
        starter = part.codeblocks[0]
        assert starter.type == 'func'
        assert starter.tags == {'Is Hidden': 'True'}
        function_names.add(starter.data['data'])

    # Every extracted function is called exactly once
    calls = [cb.data['data'] for part in sliced for cb in part.codeblocks if cb.type == 'call_func']
    assert sorted(calls) == sorted(function_names)

    # Executing the sliced templates runs exactly the original blocks, in the original order
    assert inline_calls(sliced) == [describe(cb) for cb in t.codeblocks[1:]]


def test_sliced_function_names():
    sliced = big_template().slice(30)
    names = {p.codeblocks[0].data['data'] for p in sliced[1:]}
    assert names == {f'event_Join_{i}' for i in range(1, len(sliced))}


def test_shared_line_variables_become_parameters():
    t = PlayerEvent.Join(
        [SetVariable.Assign('$i shared', 1)] +
        [PlayerAction.SendMessage(f'm{i}') for i in range(10)] +
        [PlayerAction.SendMessage('$i shared')]
    )
    sliced = t.slice(14)
    assert len(sliced) == 3
    for part in sliced[1:]:
        func = part.codeblocks[0]
        assert [(p.name, p.param_type) for p in func.args] == [('shared', ParameterType.VAR)]
    for part in sliced:
        for cb in part.codeblocks:
            if cb.type == 'call_func':
                assert [(a.name, a.scope) for a in cb.args] == [('shared', 'line')]


def test_unshared_line_variables_are_not_parameters():
    t = PlayerEvent.Join([PlayerAction.SendMessage(f'm{i}') for i in range(10)] + [SetVariable.Assign('$i local', 1)])
    for part in t.slice(10)[1:]:
        assert part.codeblocks[0].args == []
