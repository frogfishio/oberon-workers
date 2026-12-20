"""Build and run the checked worker client in isolated scratch directories."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler")
    parser.add_argument("--host", nargs="?", const=True, help="Use compiler-provided Host modules")
    args = parser.parse_args()
    tools = Path(__file__).resolve().parents[2] / "oberon-ecosystem/toolchain"
    if not args.compiler:
        subprocess.run([tools, "verify-stdlib"], check=True)
        args.compiler = Path(subprocess.check_output([tools, "compiler"], text=True).strip())
    compiler = shutil.which(str(args.compiler))
    if not compiler:
        parser.error("set --compiler to the oberon executable")
    tests = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp)
        binary = ws / "oberon"
        shutil.copy2(compiler, binary)
        print("Compiler SHA-256", hashlib.sha256(binary.read_bytes()).hexdigest(), flush=True)
        for root, name in ((tests.parents[1] / "oberon-stdlib", "stdlib"), (tests.parent, "workers"), (tests, "client")):
            target = ws / name
            shutil.copytree(root / "src", target / "src")
            shutil.copy2(root / "gritpack.toml", target)
            if (root / "README.md").is_file():
                shutil.copy2(root / "README.md", target)
        subprocess.run(["gritpack", "workspace", "init"], cwd=ws, check=True)
        for flags in ([], ["-O"]):
            out = ws / "check"
            subprocess.run([binary, "build", ".", *flags, "-o", out],
                           cwd=ws, check=True, timeout=60)
            with tempfile.TemporaryDirectory() as scratch:
                subprocess.run([out], cwd=scratch, check=True, timeout=30)
            print("Native jobs and IPv4 and IPv6 listener groups passed", flags or ["debug"])


if __name__ == "__main__":
    main()
