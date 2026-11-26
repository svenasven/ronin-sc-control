"""Offline receive-only framing analysis. Does not import a Bluetooth library."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct


def crc(data, seed, polynomial):
    for value in data:
        seed ^= value
        for _ in range(8):
            seed = (seed >> 1) ^ (polynomial if seed & 1 else 0)
    return seed


class Decoder:
    def __init__(self):
        self.buffer = bytearray()
        self.rejected_bytes = 0

    def feed(self, chunk):
        self.buffer.extend(chunk)
        frames = []
        while len(self.buffer) >= 4:
            size_version = int.from_bytes(self.buffer[1:3], "little")
            length = size_version & 0x3ff
            if (self.buffer[0] != 0x55 or not 13 <= length <= 1023
                    or crc(self.buffer[:3], 0x77, 0x8c) != self.buffer[3]):
                del self.buffer[0]
                self.rejected_bytes += 1
                continue
            if len(self.buffer) < length:
                break
            packet = bytes(self.buffer[:length])
            if crc(packet[:-2], 0x3692, 0x8408) != int.from_bytes(packet[-2:], "little"):
                del self.buffer[0]
                self.rejected_bytes += 1
                continue
            del self.buffer[:length]
            frames.append({"length": length, "version": size_version >> 10,
                "sender_raw": packet[4], "receiver_raw": packet[5],
                "sequence": int.from_bytes(packet[6:8], "little"),
                "flags_raw": packet[8], "command_set": packet[9], "command_id": packet[10],
                "payload_hex": packet[11:-2].hex(), "hex": packet.hex(), "checksums_valid": True})
        return frames


def attitude(frame):
    """Decode the tagged axes observed in Ronin-SC 1.6.0.50 status frames."""
    if (frame['command_set'], frame['command_id']) != (4, 0x66):
        return None
    payload = bytes.fromhex(frame['payload_hex'])
    if payload[:1] != b'\x01':
        return None
    axes = {}
    offset = 1
    labels = {0x22: 'tilt', 0x23: 'roll', 0x24: 'pan'}
    while offset + 2 <= len(payload):
        field, size = payload[offset:offset + 2]
        offset += 2
        end = offset + size
        if end > len(payload):
            return None
        if field in labels:
            if size != 2 or labels[field] in axes:
                return None
            axes[labels[field]] = struct.unpack_from('<h', payload, offset)[0] / 10
        offset = end
    return axes if offset == len(payload) and len(axes) == 3 else None


def analyze(report):
    streams = {}
    frames = []
    for notification in report["probe"]["notifications"]:
        key = notification["uuid"]
        decoder = streams.setdefault(key, Decoder())
        for frame in decoder.feed(bytes.fromhex(notification["hex"])):
            frames.append(dict(frame, characteristic=key))
    groups = Counter(f"{f['command_set']:02x}:{f['command_id']:02x}" for f in frames)
    return {"interpretation": "DUML-compatible framing only; payload meanings unconfirmed",
            "frames_valid": len(frames), "groups": dict(groups), "frames": frames,
            "rejected_bytes": sum(d.rejected_bytes for d in streams.values()),
            "pending_bytes": sum(len(d.buffer) for d in streams.values())}


def main():
    parser = argparse.ArgumentParser(description="Офлайн анализ полученных уведомлений, без BLE")
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = analyze(json.loads(args.input.read_text(encoding="utf-8")))
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k != "frames"}, indent=2))


if __name__ == "__main__":
    main()
