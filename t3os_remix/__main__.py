import argparse
import sys
from pathlib import Path

from .compose import build
from .rules import Refused

parser = argparse.ArgumentParser(prog="t3os_remix", description="Build the bootstrap archive of the T3OS host")
parser.add_argument("--out", type=Path, required=True)
try:
    print("bootstrap.tar sha256:" + build(Path(__file__).parent.parent, parser.parse_args().out))
except Refused as reason:
    sys.exit(f"t3os_remix: {reason}")
