"""Expand tracked public catalog archives for tools that read JSON directly."""
import gzip
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def prepare():
    for name in ('master_catalog.json', 'domestic_catalog.json'):
        target = ROOT / 'database' / name
        source = target.with_suffix(target.suffix + '.gz')
        if target.exists():
            continue
        if not source.exists():
            raise FileNotFoundError(f'필수 식품 데이터가 없습니다: {source}')
        with gzip.open(source, 'rb') as archive, target.open('wb') as output:
            while chunk := archive.read(1024 * 1024):
                output.write(chunk)
        print(f'준비 완료: {target.relative_to(ROOT)}')


if __name__ == '__main__':
    prepare()
