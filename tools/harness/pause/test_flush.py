"""Exercise the private file policy on the mounted trial filesystem."""
from hashlib import sha256
import tempfile

from phases import flush_export


def main():
    blob = bytes(range(256)) * 4096
    with tempfile.TemporaryFile(dir="/trial") as stream:
        stream.write(blob)
        stream.flush()
        stream.seek(0)
        expected = sha256(stream.read()).digest()
        flush_export(stream)
        stream.seek(0)
        assert sha256(stream.read()).digest() == expected == sha256(blob).digest()
        print("flush and re-read", len(blob), expected.hex())


if __name__ == "__main__":
    main()
