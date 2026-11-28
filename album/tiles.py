"""合成图块：用纯色块和入镜标签在本地表示获准打开的版本。

不接真实图像或人脸数据，像素本身不携带任何身份线索；可辨认身份只出现在
通过观看判定后随附的标签侧车文件里，且只列本观看者获准看到的对象。
"""
from __future__ import annotations

import hashlib
import json
import struct
import zlib
from pathlib import Path

from .model import Decision


def _chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def write_png(path: Path, width: int, height: int, rgb: tuple[int, int, int]) -> str:
    """写一张最小 RGB PNG，返回 SHA-256 指纹。"""
    raw = bytearray()
    row = bytes(rgb) * width
    for _ in range(height):
        raw.append(0)  # 每行过滤器类型 0
        raw.extend(row)
    compressed = zlib.compress(bytes(raw), 9)
    png = b"\x89PNG\r\n\x1a\n"
    png += _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    png += _chunk(b"IDAT", compressed)
    png += _chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)
    return hashlib.sha256(png).hexdigest()


def _color_from_digest(digest: str) -> tuple[int, int, int]:
    """由版本指纹派生柔和色块，保证同版本颜色稳定、不同版本可区分。"""
    numbers = tuple(int(digest[i:i + 2], 16) for i in range(0, 6, 2))
    return tuple(110 + value // 3 for value in numbers)  # type: ignore[return-value]


def deliver_tile(
    output_dir: Path,
    asset,
    decision: Decision,
) -> tuple[Path, Path]:
    """把获准版本实际落到本地：合成 PNG + 只含获准对象的标签侧车。"""
    color = _color_from_digest(asset.file_digest)
    image_path = output_dir / f"{asset.id}.png"
    digest = write_png(image_path, 24, 12, color)

    allowed_subjects = [subject for subject, _ in decision.consent_basis]
    labels = {
        "asset": asset.id,
        "group": asset.group,
        "quality": asset.quality,
        "revision": asset.revision,
        "roster_version": asset.roster_version,
        "file_digest": digest,
        "viewer": decision.viewer,
        # 侧车只列该观看者获准看到的已核清对象，不列未核清对象的任何线索。
        "allowed_subjects": allowed_subjects,
    }
    label_path = output_dir / f"{asset.id}.labels.json"
    label_path.write_text(
        json.dumps(labels, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return image_path, label_path
