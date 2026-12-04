"""Build a reproducible standalone managed-Lambda source package."""
import pathlib
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
FILES = ('fixture_independent_settlement_lambda.py', 'fixture_independent_settlement_provider.py')


def build(destination):
    with zipfile.ZipFile(destination, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name in FILES:
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, (ROOT / name).read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('usage: build_independent_settlement_package.py NEW_ZIP')
    build(sys.argv[1])
