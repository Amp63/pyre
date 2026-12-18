"""
Class definitions for code items.
"""

from enum import Enum
import re
from typing import Literal, Union
import websocket
from mcitemlib.itemlib import Item as NbtItem, MCItemlibException
from rapidnbt import DoubleTag, StringTag, CompoundTag
from dfpyre.util.style import is_ampersand_coded, ampersand_to_minimessage
from dfpyre.util.util import PyreException, warn, is_number, add_minecraft_prefix, strip_minecraft_prefix, COL_SUCCESS, COL_ERROR, COL_RESET
from dfpyre.util.codeitem import CodeItem, add_slot
from dfpyre.export.particle_item import Particle
from dfpyre.gen.action_literals import GAME_VALUE_NAME, SOUND_NAME, SOUND_ID, POTION_NAME, POTION_ID
from dfpyre.core.actiondump import ACTIONDUMP


VAR_ITEM_TYPES = [
    'String', 'Str', 'Text', 'Number', 'Num', 'Item', 'Location', 'Loc', 
    'Variable', 'Var', 'Sound', 'Snd', 'Particle', 'Potion', 'Pot', 'GameValue',
    'Vector', 'Vec', 'ParameterType', 'Parameter'
]

__all__ = ['convert_literals', 'item_from_dict', 'CodeItem', 'ArgValue', 'VAR_ITEM_TYPES'] + VAR_ITEM_TYPES


PARAMETER_TYPE_LOOKUP = ['txt', 'comp', 'num', 'loc', 'vec', 'snd', 'part', 'pot', 'item', 'any', 'var', 'list', 'dict']

VAR_SHORTHAND_REGEX = r'^\$([gsli]) (.+)$'
VAR_SCOPE_LOOKUP = {'g': 'unsaved', 's': 'saved', 'l': 'local', 'i': 'line'}

ALL_SOUND_NAMES = set(ACTIONDUMP.sound_names_by_id.values())
ALL_POTION_NAMES = set(ACTIONDUMP.potion_names_by_id.values())
SOUND_IDS_BY_NAME = {v: k for k, v in ACTIONDUMP.sound_names_by_id.items()}
POTION_IDS_BY_NAME = {v: k for k, v in ACTIONDUMP.potion_names_by_id.items()}

CODECLIENT_URL = 'ws://localhost:31375'

# Valid types that can be passed as args for a CodeBlock function
ArgValue = Union["CodeItem", str, int, float]


def convert_literals(arg: ArgValue) -> CodeItem:
    if type(arg) in {int, float}:
        return Number(arg)

    elif isinstance(arg, str):
        shorthand_match = re.match(VAR_SHORTHAND_REGEX, arg)
        if shorthand_match:
            scope = VAR_SCOPE_LOOKUP[shorthand_match.group(1)]
            return Variable(shorthand_match.group(2), scope)
        
        return String(arg)
    
    return arg


class String(CodeItem):
    """
    Represents a DiamondFire string object. (`txt`)
    """
    type = 'txt'
    version = 0

    def __init__(self, value: str, slot: int|None=None):
        super().__init__(slot)
        self.value = value
    
    def format(self, slot: int|None):
        formatted_dict = {"item": {"version": self.version, "id": self.type, "data": {"name": self.value}}}
        add_slot(formatted_dict, self._get_slot(slot))
        return formatted_dict
    
    def __repr__(self) -> str:
        return f'{self.__class__.__name__}("{self.value}")'
    
Str = String  # String alias


class Text(CodeItem):
    """
    Represents a DiamondFire styled text object (`comp`)
    """
    type = 'comp'
    version = 0

    def __init__(self, value: str, slot: int|None=None):
        super().__init__(slot)

        if is_ampersand_coded(value):
            value = ampersand_to_minimessage(value)
        self.value = value
    
    def format(self, slot: int|None):
      formatted_dict = {"item": {"version": self.version, "id": self.type, "data": {"name": self.value}}}
      add_slot(formatted_dict, self._get_slot(slot))
      return formatted_dict

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}("{self.value}")'


class Number(CodeItem):
    """
    Represents a DiamondFire number object.
    """
    type = 'num'
    version = 0

    def __init__(self, num: int|float|str, slot: int|None=None):
        super().__init__(slot)
        self.value = num
    
    def format(self, slot: int|None):
        formatted_dict = {"item": {"version": self.version, "id": self.type, "data": {"name": str(self.value)}}}
        add_slot(formatted_dict, self._get_slot(slot))
        return formatted_dict

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}({self.value})'

Num = Number  # Number alias


class Item(CodeItem, NbtItem):
    """
    Represents a Minecraft item.
    """
    type = 'item'

    def __init__(self, item_id: str, count: int=1, slot: int | None=None):
        NbtItem.__init__(self, item_id, count)
        CodeItem.__init__(self, slot)

    def format(self, slot: int|None):
        formatted_dict = {"item": {"id": self.type, "data": {"item": self.get_snbt()}}}
        add_slot(formatted_dict, self._get_slot(slot))
        return formatted_dict

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}({self.get_id()}, {self.get_count()})'
    
    @classmethod
    def from_snbt(cls, snbt: str, slot: int | None=None) -> "Item":
        """
        Create a new item from an SNBT string.

        :param str snbt: The SNBT string to create the item from.
        :param int | None slot: The chest slot to place this item in.
        """
        item = super().from_snbt(snbt)
        item.slot = slot
        return item
    
    def set_tag(self, tag_name: str, tag_value: str|int|float|String|Number):
        """
        Add a DiamondFire custom tag to this item.
        """
        if isinstance(tag_value, String):
            tag = StringTag(tag_value.value)
        elif isinstance(tag_value, str):
            tag = StringTag(tag_value)
        elif isinstance(tag_value, Number):
            tag = DoubleTag(float(tag_value.value))
        elif isinstance(tag_value, (int, float)):
            tag = DoubleTag(float(tag_value))
        
        try:
            custom_data_tag = self.get_component('minecraft:custom_data')
            if 'PublicBukkitValues' in custom_data_tag:
                pbv_tag = custom_data_tag['PublicBukkitValues']
            else:
                pbv_tag = CompoundTag()
        except MCItemlibException:
            custom_data_tag = CompoundTag()
            pbv_tag = CompoundTag()
        
        pbv_tag[f'hypercube:{tag_name}'] = tag
        custom_data_tag['PublicBukkitValues'] = pbv_tag
        
        self.set_component('minecraft:custom_data', custom_data_tag)
    
    def get_tag(self, tag_name: str) -> str|float|None:
        """
        Get a DiamondFire custom tag from this item.
        """
        try:
            custom_data_tag = self.get_component('minecraft:custom_data')
        except MCItemlibException:
            return None
        
        if custom_data_tag.is_null():
            return None
        
        pbv_tag = custom_data_tag['PublicBukkitValues']
        if pbv_tag.is_null():
            return None
        
        df_tag_value = pbv_tag[f'hypercube:{tag_name}']
        if df_tag_value.is_null():
            return None

        if df_tag_value.is_number_float():
            return df_tag_value.get_double()
        if df_tag_value.is_string():
            return df_tag_value.get_string()
    
    def remove_tag(self, tag_name: str):
        """
        Remove a DiamondFire custom tag from this item.

        Raises:
            MCItemibException: If the tag does not exist
        """
        custom_data_tag = self.get_component('minecraft:custom_data')
        pbv_tag = custom_data_tag['PublicBukkitValues']
        pbv_tag.as_tag().pop(f'hypercube:{tag_name}')

        return True
    
    def send_to_minecraft(self):
        """
        Sends this item to Minecraft automatically.
        """
        try:
            ws = websocket.WebSocket()
            ws.connect(CODECLIENT_URL)
            print(f'{COL_SUCCESS}Connected.{COL_RESET}')

            command = f'give {self.get_snbt()}'
            ws.send(command)
            ws.close()

            print(f'{COL_SUCCESS}Item sent to client successfully.{COL_RESET}')
            return 0
            
        except ConnectionRefusedError as e:
            print(f'{COL_ERROR}Could not connect to CodeClient API. Possible problems:')
            print(f'    - Minecraft is not open')
            print(f'    - CodeClient is not installed (get it here: https://modrinth.com/mod/codeclient)')
            print(f'    - CodeClient API is not enabled (enable it in CodeClient general settings){COL_RESET}')
            return 1

        except Exception as e:
            print(f'Connection failed: {e}')
            return 2


class Location(CodeItem):
    """
    Represents a DiamondFire location object.
    """
    type = 'loc'
    version = 0

    def __init__(self, x: float=0, y: float=0, z: float=0, pitch: float=0, yaw: float=0, slot: int | None=None):
        super().__init__(slot)
        self.x = float(x)
        self.y = float(y)
        self.z = float(z)
        self.pitch = float(pitch)
        self.yaw = float(yaw)
    
    def format(self, slot: int|None):
        formatted_dict =  {"item": {
            "version": self.version,
            "id": self.type,
            "data": {
                "isBlock": False,
                "loc": {
                    "x": self.x,
                    "y": self.y,
                    "z": self.z,
                    "pitch": self.pitch,
                    "yaw": self.yaw
                }
            }
        }}
        add_slot(formatted_dict, self._get_slot(slot))
        return formatted_dict

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}({self.x}, {self.y}, {self.z}, {self.pitch}, {self.yaw})'

Loc = Location  # Location alias


class Variable(CodeItem):
    """
    Represents a DiamondFire variable object.
    """
    type = 'var'
    version = 0

    def __init__(self, name: str, scope: Literal['unsaved', 'game', 'saved', 'local', 'line']='unsaved', slot: int | None=None):
        super().__init__(slot)
        self.name = name

        if scope == 'game':
            scope = 'unsaved'
        self.scope = scope

    def format(self, slot: int|None):
        formatted_dict = {"item": {"version": self.version, "id": self.type,"data": {"name": self.name, "scope": self.scope}}}
        add_slot(formatted_dict, self._get_slot(slot))
        return formatted_dict

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}({self.scope}, "{self.name}")'

Var = Variable  # Variable alias


class Sound(CodeItem):
    """
    Represents a DiamondFire sound object.
    """
    type = 'snd'
    version = 1

    def __init__(self, name_or_id: SOUND_NAME | SOUND_ID, pitch: float=1.0, vol: float=2.0, slot: int | None=None):
        super().__init__(slot)

        # Check for unrecognized sound
        name_or_id = strip_minecraft_prefix(name_or_id)
        if name_or_id not in ALL_SOUND_NAMES and name_or_id not in ACTIONDUMP.sound_names_by_id:
            warn(f'Sound "{name_or_id}" not found.')

        if name_or_id in ALL_SOUND_NAMES:
            # Convert sound names into ids
            self.sound_id = SOUND_IDS_BY_NAME[name_or_id]
        else:
            self.sound_id = name_or_id
        self.sound_id = add_minecraft_prefix(self.sound_id)

        self.pitch = pitch
        self.vol = vol

    def format(self, slot: int|None):
        formatted_dict = {"item": {"version": self.version, "id": self.type, "data": {"mappingVersion": 0, "sound": self.sound_id, "pitch": self.pitch, "vol": self.vol}}}
        add_slot(formatted_dict, self._get_slot(slot))
        return formatted_dict

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}(pitch: {self.pitch}, volume: {self.vol})'

Snd = Sound  # Sound alias


class Potion(CodeItem):
    """
    Represents a DiamondFire potion object.
    """
    type = 'pot'
    version = 1

    def __init__(self, name_or_id: POTION_NAME | POTION_ID, dur: int=1000000, amp: int=0, slot: int | None=None):
        super().__init__(slot)

        # Check for unrecognized potion
        name_or_id = strip_minecraft_prefix(name_or_id) 
        if name_or_id not in ALL_POTION_NAMES and name_or_id not in ACTIONDUMP.potion_names_by_id:
            warn(f'Potion "{name_or_id}" not found.')
        
        if name_or_id in ALL_POTION_NAMES:
            # Convert potion names into ids
            self.potion_id = POTION_IDS_BY_NAME[name_or_id]
        else:
            self.potion_id = name_or_id
        self.potion_id = add_minecraft_prefix(self.potion_id)
        
        self.dur = dur
        self.amp = amp
    
    def format(self, slot: int|None):
        formatted_dict = {"item": {"version": self.version, "id": self.type,"data": {"mappingVersion": 0, "pot": self.potion_id, "dur": self.dur, "amp": self.amp}}}
        add_slot(formatted_dict, self._get_slot(slot))
        return formatted_dict

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}(effect: {self.potion_id}, duration: {self.dur}, amplifier: {self.amp})'

Pot = Potion  # Potion alias


class GameValue(CodeItem):
    """
    Represents a DiamondFire game value object.
    """
    type = 'g_val'
    version = 0

    def __init__(self, name: GAME_VALUE_NAME, target: str='Default', slot: int | None=None):
        super().__init__(slot)

        if name not in set(GAME_VALUE_NAME.__args__):
            warn(f'Game value name "{name}" not found.')
        
        self.name = name
        self.target = target
    
    def format(self, slot: int|None):
        formatted_dict = {"item": {"version": self.version, "id": self.type, "data": {"type": self.name, "target": self.target}}}
        add_slot(formatted_dict, self._get_slot(slot))
        return formatted_dict

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}({self.name}, target: {self.target})'


class Vector(CodeItem):
    """
    Represents a DiamondFire vector object.
    """
    type = 'vec'
    version = 0

    def __init__(self, x: float=0.0, y: float=0.0, z: float=0.0, slot: int | None=None):
        super().__init__(slot)
        self.x = float(x)
        self.y = float(y)
        self.z = float(z)
    
    def format(self, slot: int|None):
        formatted_dict = {"item": {"version": self.version, "id": self.type, "data": {"x": self.x, "y": self.y, "z": self.z}}}
        add_slot(formatted_dict, self._get_slot(slot))
        return formatted_dict

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}({self.x}, {self.y}, {self.z})'

Vec = Vector  # Vector alias


class ParameterType(Enum):
    STRING = 0
    TEXT = 1
    NUMBER = 2
    LOCATION = 3
    VECTOR = 4
    SOUND = 5
    PARTICLE = 6
    POTION_EFFECT = 7
    ITEM = 8
    ANY = 9
    VAR = 10
    LIST = 11
    DICT = 12

    def get_string_value(self) -> str:
        return PARAMETER_TYPE_LOOKUP[self.value]

class Parameter(CodeItem):
    """
    Represents a DiamondFire parameter object.
    """
    type = 'pn_el'
    version = 0

    def __init__(self, name: str, param_type: ParameterType, plural: bool=False, optional: bool=False, 
                 description: str="", note: str="", default_value=None, slot: int | None=None):
        super().__init__(slot)
        self.name = name
        self.param_type = param_type
        self.plural = plural
        self.optional = optional
        self.description = description
        self.note = note
        self.default_value = convert_literals(default_value)
    
    def format(self, slot: int):
        formatted_dict = {"item": {
            "version": self.version,
            "id": self.type,
            "data": {
                "name": self.name,
                "type": self.param_type.get_string_value(),
                "plural": self.plural,
                "optional": self.optional,
            }}
        }
        add_slot(formatted_dict, self._get_slot(slot))

        if self.description:
            formatted_dict['item']['data']['description'] = self.description
        if self.note:
            formatted_dict['item']['data']['note'] = self.note
        if self.default_value is not None:
            if not self.optional:
                warn(f'For parameter "{self.name}": Default value cannot be set if optional is False.')
            elif self.plural:
                warn(f'For parameter "{self.name}": Default value cannot be set while plural is True.')
            else:
                formatted_dict['item']['data']['default_value'] = self.default_value.format(None)['item']
        
        return formatted_dict
    
    def __repr__(self) -> str:
        raw_type = str(self.param_type).partition('.')[2]
        return f'{self.__class__.__name__}({self.name}, type: {raw_type})'


class _Tag(CodeItem):
    """
    Represents a CodeBlock action tag.
    """
    type = 'bl_tag'
    version = 0

    def __init__(self, tag_data: dict, slot: int | None=None):
        super().__init__(slot)
        self.tag_data = tag_data
    
    def format(self, slot: int|None):
        formatted_dict = {"item": {"version": self.version, "id": self.type, "data": self.tag_data}}
        add_slot(formatted_dict, self._get_slot(slot))
        return formatted_dict

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}({self.tag_data})'


def item_from_dict(item_dict: dict, preserve_item_slots: bool):
    item_id = item_dict['item']['id']
    item_data = item_dict['item']['data']
    item_slot = item_dict['slot'] if preserve_item_slots else None

    if item_id == 'item':
        return Item.from_snbt(item_data['item'], item_slot)
    
    elif item_id == 'txt':
        return String(item_data['name'], item_slot)
    
    elif item_id == 'comp':
        return Text(item_data['name'], item_slot)
    
    elif item_id == 'num':
        num_value = item_data['name']
        if is_number(num_value):
            num_value = float(item_data['name'])
            if num_value % 1 == 0:
                num_value = int(num_value)
            return Number(num_value, item_slot)
        return Number(num_value, item_slot)
    
    elif item_id == 'loc':
        item_loc = item_data['loc']
        return Location(item_loc['x'], item_loc['y'], item_loc['z'], item_loc['pitch'], item_loc['yaw'], item_slot)
    
    elif item_id == 'var':
        return Variable(item_data['name'], item_data['scope'], item_slot)
    
    elif item_id == 'snd':
        return Sound(item_data['sound'], item_data['pitch'], item_data['vol'], item_slot)
    
    elif item_id == 'part':
        return Particle.from_data(item_data, item_slot)
    
    elif item_id == 'pot':
        return Potion(item_data['pot'], item_data['dur'], item_data['amp'], item_slot)
    
    elif item_id == 'g_val':
        return GameValue(item_data['type'], item_data['target'], item_slot)
    
    elif item_id == 'vec':
        return Vector(item_data['x'], item_data['y'], item_data['z'], item_slot)
    
    elif item_id == 'pn_el':
        description = item_data.get('description') or ''
        note = item_data.get('note') or ''
        param_type = ParameterType(PARAMETER_TYPE_LOOKUP.index(item_data['type']))
        if item_data['optional']:
            if 'default_value' in item_data:
                default_value_dict = {'item': item_data['default_value'], 'slot': None}
                default_value_item = item_from_dict(default_value_dict, preserve_item_slots)
                return Parameter(item_data['name'], param_type, item_data['plural'], True, description, note, default_value_item, item_slot)
            return Parameter(item_data['name'], param_type, item_data['plural'], True, description, note, slot=item_slot)
        return Parameter(item_data['name'], param_type, item_data['plural'], False, description, note, slot=item_slot)
    
    elif item_id == 'bl_tag':
        if 'variable' in item_data:
            return _Tag(item_data, item_slot)
    
    elif item_id == 'hint':  # Ignore hints
        return
    
    else:
        raise PyreException(f'Unrecognized item id `{item_id}`')
