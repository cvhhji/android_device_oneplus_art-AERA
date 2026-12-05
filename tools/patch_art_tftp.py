import argparse
from pathlib import Path


OLD = '''\tif (response_size != 0) {
\t\t/* Header (4 bytes) + data size */
\t\tsend_len = 4 + response_size;
\t\tif (send_len > p - buf) {
\t\t\tlog_err("requested data of %ld bytes but only read %ld bytes from file, rejecting\\n",
\t\t\t\tresponse_size, len);
\t\t\treturn -EINVAL;
\t\t}
\t} else {
\t\tsend_len = p - buf;
\t}'''
NEW = '''\tsend_len = 4 + (response_size && response_size < (size_t)len ?
\t\t\t(size_t)response_size : (size_t)len);'''


def patch(path):
    source = path.read_text(encoding="utf-8")
    if source.count(OLD) == 1:
        path.write_text(source.replace(OLD, NEW), encoding="utf-8", newline="\n")
    elif OLD in source or source.count(NEW) != 1:
        raise SystemExit("Unexpected pinned TFTP payload length implementation")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    patch(args.source)
    print("TFTP reads preserve EOF and never exceed available file bytes")


if __name__ == "__main__":
    main()
