"""Public CFFEX equity-index futures Slot Resolution API."""

from .slots import SLOTS as SLOTS
from .slots import ContractMetadata as ContractMetadata
from .slots import DailySlotResolution as DailySlotResolution
from .slots import DailyUniverseEvidence as DailyUniverseEvidence
from .slots import Slot as Slot
from .slots import SlotMapping as SlotMapping
from .slots import SlotResolutionError as SlotResolutionError
from .slots import expected_slot_months as expected_slot_months
from .slots import resolve_daily_slots as resolve_daily_slots
