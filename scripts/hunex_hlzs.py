"""Decode the HLZS 0x20-byte-header / 4096-byte dictionary variant.

Literal bits are LSB-first, dictionary begins zeroed and the write cursor is 0.
The caller proves the version field. Size/extent/token checks are mandatory.
"""
import struct


def decode_lzs(data, output_size):
    if type(output_size) is not int or not 0 <= output_size <= 256*1024*1024:
        raise ValueError("Unsupported HLZS output size")
    dictionary = bytearray(4096)
    output = bytearray()
    cursor = position = 0
    while len(output) < output_size:
        if position >= len(data):
            raise ValueError("Truncated HLZS flags")
        flags = data[position]
        position += 1
        for bit in range(8):
            if len(output) == output_size:
                break
            if flags & (1 << bit):
                if position >= len(data):
                    raise ValueError("Truncated HLZS literal")
                values = bytes([data[position]])
                position += 1
                for value in values:
                    output.append(value)
                    dictionary[cursor] = value
                    cursor = (cursor+1) & 4095
            else:
                if position+2 > len(data):
                    raise ValueError("Truncated HLZS back-reference")
                low, high = data[position:position+2]
                position += 2
                start = (((high & 0xf0) << 4) | low) + 18
                count = (high & 15) + 3
                if len(output)+count > output_size:
                    raise ValueError("HLZS token exceeds output size")
                for index in range(count):
                    value = dictionary[(start+index) & 4095]
                    output.append(value)
                    dictionary[cursor] = value
                    cursor = (cursor+1) & 4095
    if position != len(data):
        raise ValueError("Unconsumed HLZS payload")
    return bytes(output)


def decompress(data):
    if len(data) < 32:
        raise ValueError("Truncated HLZS header")
    magic, version, stored, logical = struct.unpack_from("<4sIII", data)
    if magic != b"HLZS" or 32+stored != len(data):
        raise ValueError("Unsupported HLZS envelope")
    return decode_lzs(data[32:], logical)
