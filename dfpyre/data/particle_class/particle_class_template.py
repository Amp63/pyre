from dfpyre.util.util import warn, add_minecraft_prefix, strip_minecraft_prefix
from dfpyre.util.codeitem import CodeItem, add_slot
from dfpyre.core.actiondump import ACTIONDUMP
from dfpyre.gen.action_literals import PARTICLE_NAME, PARTICLE_ID


ALL_PARTICLE_NAMES = set(ACTIONDUMP.particle_names_by_id.values())
ALL_PARTICLE_IDS = set(ACTIONDUMP.particle_names_by_id.keys())
PARTICLE_IDS_BY_NAME = {v: k for k, v in ACTIONDUMP.particle_names_by_id.items()}


def _parse_color_value(color: tuple[int, int, int] | str):
    if isinstance(color, tuple):
        r, g, b = color
        hex_str = f'{r:02x}{g:02x}{b:02x}'
    else:
        hex_str = color.strip().removeprefix('#')
            
    return int(hex_str, base=16)


class Particle(CodeItem):
    """
    Represents a DiamondFire particle object.
    """
    type = 'part'
    version = 1
    
    def __init__(
            self, name_or_id: PARTICLE_NAME | PARTICLE_ID,
            amount: int=1, horizontal_spread: float=0.0, vertical_spread: float=0.0, 
            size: float=None, size_variation: int=None,
            motion: tuple[float, float, float]=None, motion_variation: int=None,
            color: tuple[int, int, int] | str=None, color_variation: int=None,
            fade_color: tuple[int, int, int] | str=None,
            duration: int=None,
            opacity: int=None,
            roll: float=None,
            material: str=None,
            power: float=None,
            water_blocks: int=None, burst_impulse: float=None,
            slot: int | None=None
        ):
        super().__init__(slot)

        name_or_id = strip_minecraft_prefix(name_or_id)
        if name_or_id not in ALL_PARTICLE_NAMES and name_or_id not in ALL_PARTICLE_IDS:
            warn(f'Particle "{name_or_id}" not found.')

        par_id = name_or_id
        if name_or_id in ALL_PARTICLE_NAMES:
            # Convert particle names into ids
            par_id = PARTICLE_IDS_BY_NAME[name_or_id]
        else:
            par_id = name_or_id
        par_id = add_minecraft_prefix(par_id)


        sub_data = {}

        if size is not None:
            sub_data['size'] = size
        
        if size_variation is not None:
            sub_data['sizeVariation'] = size_variation
        
        if motion is not None:
            sub_data['x'] = motion[0]
            sub_data['y'] = motion[1]
            sub_data['z'] = motion[2]
        
        if motion_variation is not None:
            sub_data['motionVariation'] = motion_variation
        
        if color is not None:
            sub_data['rgb'] = _parse_color_value(color)
        
        if color_variation is not None:
            sub_data['colorVariation'] = color_variation
        
        if fade_color is not None:
            sub_data['rgb_fade'] = _parse_color_value(fade_color)
        
        if duration is not None:
            sub_data['time'] = duration
        
        if opacity is not None:
            sub_data['opacity'] = opacity
        
        if roll is not None:
            sub_data['roll'] = roll
        
        if material is not None:
            sub_data['material'] = strip_minecraft_prefix(material).upper()  # DF stores Bukkit material names (e.g. 'STONE')

        if power is not None:
            sub_data['power'] = power

        if water_blocks is not None:
            sub_data['waterBlocks'] = water_blocks

        if burst_impulse is not None:
            sub_data['burstImpulse'] = burst_impulse
        
        self.particle_data = {
            'mappingVersion': 0,
            'particle': par_id,
            'cluster': {'amount': amount, 'horizontal': horizontal_spread, 'vertical': vertical_spread},
            'data': sub_data
        }
    
    @staticmethod
    def from_data(particle_data: dict, slot: int|None):
        p = Particle('dust', slot=slot)
        p.particle_data = particle_data
        return p
    
    def format(self, slot: int|None):
        formatted_dict = {"item": {"version": self.version, "id": self.type, "data": self.particle_data}}
        add_slot(formatted_dict, self._get_slot(slot))
        return formatted_dict

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}({self.particle_data})'
