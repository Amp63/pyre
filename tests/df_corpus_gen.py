"""
Generates a corpus from the actiondump covering every non-deprecated action, every tag option,
every sub-action and every event, for recording with CodeClient (pytest --record-df --df-corpus ...).

Blocks are placed without arguments: the recordings check action names, sub-actions, tag names,
tag options, tag slots and block structure, which is everything DF re-serializes from pyre's output.
Tags are set to non-default options, since DF accepts any valid option (a default only reflects pyre's choice).

Templates are split by length and grouped (one group per block type, plus sub-actions and events)
so a group can be recorded on its own if the whole corpus doesn't fit on the plot.
"""

from typing import Callable

from dfpyre import DFTemplate, Function
from dfpyre.core.actiondump import ACTION_DATA, SUBACTION_LOOKUP, ActionDataEntry
from dfpyre.core.codeblock import CodeBlock, CONDITIONAL_CODEBLOCKS

MAX_TEMPLATE_LENGTH = 40  # Template length in Minecraft blocks, including the function block

ACTION_BLOCK_TYPES = [
    'player_action', 'entity_action', 'game_action', 'set_var', 'control', 'select_obj',
    'repeat', 'if_player', 'if_entity', 'if_game', 'if_var',
]
EVENT_BLOCK_TYPES = ['event', 'entity_event', 'game_event']

# Actions that take a sub-action, and the conditional blocks their sub-actions can come from (from the actiondump)
SUBACTION_BLOCKS = {
    ('select_obj', 'PlayersCond'): ['if_player', 'if_var', 'if_game'],
    ('select_obj', 'EntitiesCond'): ['if_entity', 'if_var', 'if_game'],
    ('select_obj', 'FilterCondition'): ['if_player', 'if_entity', 'if_var', 'if_game'],
    ('repeat', 'While'): ['if_player', 'if_entity', 'if_var', 'if_game'],
    ('repeat', 'DoWhile'): ['if_player', 'if_entity', 'if_var', 'if_game'],
}

Unit = list[CodeBlock]  # Blocks that must stay in the same template (e.g. a conditional and its brackets)


def tag_variants(action_data: ActionDataEntry) -> list[dict[str, str]]:
    """
    Tag settings that together use every non-default option of every tag at least once.
    Returns [{}] for actions without tags.
    """
    non_default_options = {
        tag.name: [o.name for o in tag.options if o.name != tag.default]
        for tag in action_data.tags
    }
    variant_count = max((len(options) for options in non_default_options.values()), default=0)
    if variant_count == 0:
        return [{}]
    return [
        {name: options[i % len(options)] for name, options in non_default_options.items() if options}
        for i in range(variant_count)
    ]


def _with_brackets(block: CodeBlock, bracket_type: str) -> Unit:
    return [block, CodeBlock.new_bracket('open', bracket_type), CodeBlock.new_bracket('close', bracket_type)]


def action_unit(block_type: str, action: str, tags: dict[str, str]) -> Unit:
    if block_type in CONDITIONAL_CODEBLOCKS:
        return _with_brackets(CodeBlock.new_conditional(block_type, action, (), tags, False), 'norm')
    block = CodeBlock.new_action(block_type, action, (), tags)
    if block_type == 'repeat':
        return _with_brackets(block, 'repeat')
    return [block]


def subaction_unit(block_type: str, action: str, sub_action: str, inverted: bool) -> Unit:
    condition_type, condition_action = SUBACTION_LOOKUP[sub_action]
    tags = tag_variants(ACTION_DATA[condition_type][condition_action])[0]
    block = CodeBlock.new_subaction_block(block_type, action, (), tags, sub_action, inverted)
    if block_type == 'repeat':
        return _with_brackets(block, 'repeat')
    return [block]


def _unit_length(unit: Unit) -> int:
    return sum(block.get_length() for block in unit)


def chunk_units(group: str, units: list[Unit]) -> dict[str, Callable[[], DFTemplate]]:
    """Packs units into functions named "gen <group> NN", each at most MAX_TEMPLATE_LENGTH long."""
    chunks: list[list[Unit]] = [[]]
    length = 2  # Function block
    for unit in units:
        unit_length = _unit_length(unit)
        if chunks[-1] and length + unit_length > MAX_TEMPLATE_LENGTH:
            chunks.append([])
            length = 2
        chunks[-1].append(unit)
        length += unit_length

    templates = {}
    for i, chunk in enumerate(chunks, start=1):
        name = f'gen {group} {i:02d}'
        templates[name] = lambda name=name, chunk=chunk: Function(name, codeblocks=[b for unit in chunk for b in unit])
    return templates


def action_group(block_type: str) -> list[Unit]:
    units = []
    for action, action_data in sorted(ACTION_DATA[block_type].items()):
        if action_data.is_deprecated or (block_type, action) in SUBACTION_BLOCKS:
            continue
        for tags in tag_variants(action_data):
            units.append(action_unit(block_type, action, tags))
    return units


def subaction_group() -> list[Unit]:
    units = []
    # Every sub-action once, on the block that accepts all four conditional types
    for sub_action in sorted(SUBACTION_LOOKUP):
        units.append(subaction_unit('select_obj', 'FilterCondition', sub_action, False))
    # Every sub-action block with one sub-action from each conditional type it accepts
    for (block_type, action), condition_types in SUBACTION_BLOCKS.items():
        for condition_type in condition_types:
            sub_action = sorted(k for k, v in SUBACTION_LOOKUP.items() if v[0] == condition_type)[0]
            units.append(subaction_unit(block_type, action, sub_action, True))
    return units


def event_templates(excluded_starters: set[str]) -> dict[str, Callable[[], DFTemplate]]:
    """One template per event, since DF only allows one of each event per plot."""
    templates = {}
    for block_type in EVENT_BLOCK_TYPES:
        for action in sorted(ACTION_DATA[block_type]):
            if f'{block_type}:{action}' in excluded_starters:
                continue
            templates[f'gen events {block_type} {action}'] = (
                lambda block_type=block_type, action=action: DFTemplate([CodeBlock.new_event(block_type, action, False)])
            )
    return templates


def generate_corpus(excluded_starters: set[str]) -> dict[str, dict[str, Callable[[], DFTemplate]]]:
    """
    Returns {group: {template name: template factory}}.
    `excluded_starters` are events already used by the hand-written corpus.
    """
    groups = {block_type: chunk_units(block_type, action_group(block_type)) for block_type in ACTION_BLOCK_TYPES}
    groups['subactions'] = chunk_units('subactions', subaction_group())
    groups['events'] = event_templates(excluded_starters)
    return groups
