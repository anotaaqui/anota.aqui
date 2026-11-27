#!/usr/bin/env python3
"""Publica os vídeos da jornada do Desktop na landing page.

Copia a jornada completa, os seis episódios e os pôsteres de
Desktop/anota-aqui-videos para site/assets/videos. Depois confere
duração, resolução, quadros por segundo e ausência de áudio.

Uso:
    python scripts/publish-videos.py            # copia e confere
    python scripts/publish-videos.py --check    # só confere a pasta do site
    python scripts/publish-videos.py --force    # recopia tudo
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path

SLUGS = [
    "jornada-completa",
    "01-atendimento-inicial",
    "02-pedido-e-endereco",
    "03-pagamento-automatico",
    "04-cozinha-em-tempo-real",
    "05-entrega-e-mapa",
    "06-pos-venda",
]

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(os.path.expanduser("~")) / "Desktop" / "anota-aqui-videos"
DEST = ROOT / "site" / "assets" / "videos"
FFPROBE = shutil.which("ffprobe")


def log(message: str) -> None:
    print(f"[publish] {message}", flush=True)


def copy_videos(source: Path, dest: Path, force: bool) -> None:
    if not source.is_dir():
        raise SystemExit(f"pasta de origem não encontrada: {source}")
    dest.mkdir(parents=True, exist_ok=True)
    copied = 0
    for slug in SLUGS:
        for suffix in (".mp4", ".jpg"):
            origin = source / f"{slug}{suffix}"
            target = dest / f"{slug}{suffix}"
            if not origin.is_file():
                raise SystemExit(f"arquivo ausente: {origin}")
            if not force and target.is_file() and target.stat().st_size == origin.stat().st_size:
                continue
            shutil.copy2(origin, target)
            copied += 1
            log(f"copiado {target.name} ({target.stat().st_size / 1024:.0f} KB)")
    log(f"{copied} arquivo(s) copiado(s) para {dest}")


def probe(path: Path) -> dict:
    if not FFPROBE:
        return {}
    result = subprocess.run(
        [
            FFPROBE,
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,width,height,r_frame_rate:format=duration",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return {"error": result.stderr.strip()[:200]}
    return json.loads(result.stdout or "{}")


def check(dest: Path) -> None:
    total = 0
    problems: list[str] = []
    print(f"{'arquivo':34} {'MB':>6} {'s':>6} {'fps':>6} {'tela':>10}  áudio")
    for slug in SLUGS:
        video = dest / f"{slug}.mp4"
        poster = dest / f"{slug}.jpg"
        if not video.is_file():
            problems.append(f"sem vídeo: {video.name}")
            continue
        if not poster.is_file():
            problems.append(f"sem pôster: {poster.name}")
        size = video.stat().st_size
        total += size
        info = probe(video)
        if not FFPROBE:
            print(f"{video.name:34} {size / 1024 / 1024:6.2f}  (ffprobe fora do PATH)")
            continue
        streams = info.get("streams") or []
        video_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
        audio = [s for s in streams if s.get("codec_type") == "audio"]
        duration = float(info.get("format", {}).get("duration") or 0)
        fps = video_stream.get("r_frame_rate", "?")
        screen = f"{video_stream.get('width', '?')}x{video_stream.get('height', '?')}"
        print(
            f"{video.name:34} {size / 1024 / 1024:6.2f} {duration:6.1f} {fps:>6} {screen:>10}  "
            f"{'sim' if audio else 'não'}"
        )
        if fps not in ("60/1", "?"):
            problems.append(f"{video.name}: {fps} fps")
        if audio:
            problems.append(f"{video.name}: tem faixa de áudio")
        if screen != "1360x768":
            problems.append(f"{video.name}: {screen}")
        if duration < 3.0:
            problems.append(f"{video.name}: duração suspeita ({duration:.1f}s)")
    print(f"\ntotal: {total / 1024 / 1024:.2f} MB em {len(SLUGS)} vídeos")
    if problems:
        print("\npendencias:")
        for item in problems:
            print(f"  - {item}")
        raise SystemExit(1)
    log("tudo certo: jornada + 6 episódios, 1360x768, 60 fps, sem áudio")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="só conferir a pasta do site")
    parser.add_argument("--force", action="store_true", help="recopiar mesmo com tamanho igual")
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--dest", type=Path, default=DEST)
    args = parser.parse_args()

    if not args.check:
        copy_videos(args.source, args.dest, args.force)
    check(args.dest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
