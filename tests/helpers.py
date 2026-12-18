"""
Shared helpers for the pyre test suite.
"""

import copy
import json
import re
from dfpyre import *
from dfpyre.core.codeblock import CodeBlock
from dfpyre.util.util import df_decode


def decode(template_or_code: 'DFTemplate | str') -> dict:
    """Return the template JSON as a dict, building the template first if necessary."""
    code = template_or_code if isinstance(template_or_code, str) else template_or_code.build()
    return json.loads(df_decode(code))


def normalize(template_dict: dict) -> dict:
    """
    Normalize a template dict so pyre's output can be compared with a template exported from DiamondFire.
    Ignores differences that do not change meaning:
      - item order within a chest (items are sorted by slot)
      - empty `args` on brackets / else blocks
      - item `version` keys (older exports predate them)
      - the DF_NBT data-version marker inside item SNBT
    """
    template_dict = copy.deepcopy(template_dict)
    for block in template_dict['blocks']:
        if 'args' in block:
            if not block['args']['items']:
                del block['args']
                continue
            for item in block['args']['items']:
                item['item'].pop('version', None)
                if item['item']['id'] == 'item':
                    item['item']['data']['item'] = re.sub(r'DF_NBT:\d+,', '', item['item']['data']['item'])
            block['args']['items'].sort(key=lambda i: i.get('slot', -1))
    return template_dict


def arg_items(block: dict) -> list[dict]:
    """Return the non-tag items of a built block."""
    return [i for i in block['args']['items'] if i['item']['id'] != 'bl_tag']


def tag_options(block: dict) -> dict[str, str]:
    """Return {tag name: selected option} for a built block."""
    return {
        i['item']['data']['tag']: i['item']['data']['option']
        for i in block['args']['items'] if i['item']['id'] == 'bl_tag'
    }


def block_skeleton(template: DFTemplate) -> list[str]:
    """A compact, readable description of a template's block structure."""
    out = []
    for cb in template.codeblocks:
        if cb.type == 'bracket':
            out.append(('{' if cb.data['direct'] == 'open' else '}') + cb.data['type'][0])
        else:
            out.append(f'{cb.type}:{cb.data.get("data", cb.action_name)}')
    return out


def named_item(item_id: str, name: str) -> Item:
    item = Item(item_id)
    item.set_name(name)
    return item


def tagged_item(item_id: str, tag: str, value) -> Item:
    item = Item(item_id)
    item.set_tag(tag, value)
    return item


# A corpus of templates that together touch every codeblock type, every code item type
# and the optional codeblock features (targets, tags, NOT, sub-actions, LS-CANCEL, else).
# These templates must survive build -> from_code -> build and
# build -> from_code -> generate_script -> exec -> build without changes.
TEMPLATE_CORPUS = {
    'actions_and_items': lambda: PlayerEvent.Join([
        PlayerAction.SendMessage(Text('<green>Hello %default')),
        PlayerAction.SendMessage(Text("quotes: it's \"here\""), target=Target.ALL_PLAYERS),
        PlayerAction.SendMessage('multi\nline', alignment_mode='Centered'),
        PlayerAction.GiveItems(Item('diamond_sword')),
        PlayerAction.GiveItems(Item('steak', 10)),
        PlayerAction.GiveItems(named_item('stick', '&aMagic stick')),
        PlayerAction.GiveItems(tagged_item('stick', 'power', 5)),
        PlayerAction.PlaySound(Sound('Pling', 2.0, 0.5)),
        PlayerAction.GivePotion(Potion('Speed', 100, 2)),
        SetVariable.Assign('$i num', 2.5),
        SetVariable.Assign('$i expr', Number('%math(%var(num)+1)')),
        SetVariable.Assign('$s saved', GameValue('Location', 'Selection')),
        SetVariable.Assign('$l loc', Location(1, 2, 3, 10, 20)),
        SetVariable.Assign('$g vec', Vector(1, 2, 3)),
        SetVariable.Assign(Variable("it's"), GameValue('Player Count')),
        EntityAction.Heal(20, target=Target.LAST_ENTITY),
        GameAction.SetBlock(Item('stone'), Location(1.5, 2.5, 3.5)),
    ]),
    'particles': lambda: PlayerEvent.Join([
        PlayerAction.Particle(Particle.Dust(color=(255, 0, 0), size=1.5), Location(1, 2, 3)),
        PlayerAction.Particle(Particle.Cloud(amount=5, horizontal_spread=0.5), Location(1, 2, 3)),
    ]),
    'conditionals': lambda: PlayerEvent.RightClick([
        IfVariable.Equals('$i x', 5, codeblocks=[
            IfPlayer.IsSneaking(inverted=True, codeblocks=[
                Control.Wait(1),
            ]),
        ]),
        Else([
            IfEntity.IsGrounded(target=Target.DEFAULT, codeblocks=[]),
        ]),
        IfGame.BlockEquals(Location(1, 2, 3), Item('stone'), codeblocks=[]),
    ]),
    'repeats_and_select': lambda: PlayerEvent.Join([
        Repeat.Multiple('$i j', 10, codeblocks=[
            SelectObject.AllPlayers(),
        ]),
        Repeat.While('$i x', 5, sub_action='<', codeblocks=[Control.Wait()]),
        SelectObject.PlayersCond(Item('diamond'), sub_action='HasItem', inverted=True),
    ]),
    'function_with_params': lambda: Function(
        'my func',
        Parameter('p', ParameterType.NUMBER, optional=True, default_value=5, description='desc', note='note'),
        Parameter('q', ParameterType.TEXT, plural=True),
        is_hidden='True',
        codeblocks=[
            CallFunction('other', 1, '$i p'),
            StartProcess('proc'),
        ]
    ),
    'process': lambda: Process('proc', codeblocks=[Control.Wait(5)]),
    'ls_cancel_event': lambda: PlayerEvent.Join(ls_cancel=True, codeblocks=[Control.Wait()]),
    'entity_event': lambda: EntityEvent.FallingBlockLand([
        PlayerAction.SendMessage('landed', target=Target.ALL_PLAYERS),
    ]),
    'game_event': lambda: GameEvent.PlotStartup([PlayerAction.SendMessage('up')]),
}
