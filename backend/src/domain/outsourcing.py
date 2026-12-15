from typing import Literal

OutsourceProcess = Literal['etching', 'oil_filling', 'plating', 'polishing', 'cnc', 'resin_dropping', 'rubber_coating']
OUTSOURCE_PROCESS_NAMES: dict[OutsourceProcess, str] = {
    'etching': '蚀字',
    'oil_filling': '填油',
    'plating': '电镀',
    'polishing': '抛光',
    'cnc': 'CNC',
    'resin_dropping': '滴胶',
    'rubber_coating': '包胶',
}
