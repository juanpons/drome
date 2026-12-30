"""A clip of the camera's JPEG frames as Motion JPEG in AVI, which VLC, Windows' players and ffmpeg
play, written with no encoder: each frame is kept as the camera sent it."""
import struct

MEDIA_TYPE = "video/x-msvideo"
KEYFRAME, HAS_INDEX = 0x10, 0x10


def size_of(jpeg):
    """(width, height) from a JPEG's frame header, or (640, 480), the Sumo's, if it has none."""
    i = 2
    while i + 9 <= len(jpeg) and jpeg[i] == 0xFF:
        marker, length = jpeg[i + 1], struct.unpack_from(">H", jpeg, i + 2)[0]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack_from(">HH", jpeg, i + 5)
            return width, height
        i += 2 + length
    return 640, 480


def chunk(fourcc, data):
    return fourcc + struct.pack("<I", len(data)) + data + b"\0" * (len(data) & 1)


def listed(kind, data):
    return chunk(b"LIST", kind + data)


def avi(frames, per_second):
    """The AVI of `frames`, JPEGs, played at `per_second` frames a second."""
    if not frames:
        raise ValueError("a clip needs one frame at least")
    width, height = size_of(frames[0])
    largest, rate = max(map(len, frames)), max(1, round(per_second * 1000))
    main = struct.pack("<14I", round(1e9 / rate), round(sum(map(len, frames)) * per_second / len(frames)), 0,
                       HAS_INDEX, len(frames), 0, 1, largest, width, height, 0, 0, 0, 0)
    stream = struct.pack("<4s4sIHHIIIIIIIIhhhh", b"vids", b"MJPG", 0, 0, 0, 0, 1000, rate, 0, len(frames),
                         largest, 0xFFFFFFFF, 0, 0, 0, width, height)
    form = struct.pack("<IiiHH4sIiiII", 40, width, height, 1, 24, b"MJPG", width * height * 3, 0, 0, 0, 0)
    header = listed(b"hdrl", chunk(b"avih", main) + listed(b"strl", chunk(b"strh", stream) + chunk(b"strf", form)))
    movi, index, offset = [], [], 4  # Offsets count from the "movi" that begins the list's data.
    for jpeg in frames:
        movi.append(chunk(b"00dc", jpeg))
        index.append(struct.pack("<4sIII", b"00dc", KEYFRAME, offset, len(jpeg)))
        offset += len(movi[-1])
    body = header + listed(b"movi", b"".join(movi)) + chunk(b"idx1", b"".join(index))
    return b"RIFF" + struct.pack("<I", 4 + len(body)) + b"AVI " + body
