"""Turn raw 16 bit Modbus registers into values."""


def to_value(words: list[int], spec: dict) -> float:
    kind = spec["type"]
    if kind == "uint16":
        raw = words[0]
    elif kind == "int16":
        raw = words[0] - 0x8000 if words[0] > 0x7FFF else words[0]
    elif kind == "uint32":
        raw = words[0] << 16 | words[1]
    else:
        raise ValueError(f"unknown register type {kind}")
    return raw * spec.get("scale", 1)
