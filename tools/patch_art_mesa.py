import argparse
import hashlib
import json
from pathlib import Path


def patch(root, output):
    devices = root / "src/freedreno/common/freedreno_devices.py"
    if 'GPUId(chip_id=0xffff44051431, name="Adreno (TM) 850")' not in devices.read_text():
        raise ValueError("The pinned Mesa tree lacks the art KGSL chip")
    path = root / "src/freedreno/ir3/ir3.c"
    source = path.read_text()
    start = source.index("ir3_supports_rpt(struct ir3_compiler *compiler, unsigned opc)")
    end = source.index("\n}", start) + 2
    function = source[start:end]
    before = "   case 4:\n      return opc != OPC_RCP;\n"
    after = ("   case 4:\n"
             "      if ((compiler->dev_id->chip_id & UINT64_C(0xffffffff)) == UINT64_C(0x44051431))\n"
             "         return false;\n"
             "      return opc != OPC_RCP;\n")
    if after not in function:
        if function.count(before) != 1:
            raise ValueError("The pinned Mesa repeat predicate changed")
        source = source[:start] + function.replace(before, after, 1) + source[end:]
        path.write_text(source, newline="\n")
    output.write_text(json.dumps({
        "mesa_commit": "406c855703729224ee9eb2cbe9334f687167f99d",
        "kgsl_chip_id": "0x44051431",
        "repeat_workaround": "category 4 disabled only for the art chip",
        "reference": "https://github.com/Droid-Deck/Drivers/pull/8",
        "devices_sha256": hashlib.sha256(devices.read_bytes()).hexdigest(),
        "ir3_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    patch(args.source, args.report)
