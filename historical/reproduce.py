"""Refit both historical studies in a clean directory. No downloaded code or stored fits."""
import argparse
import csv
import hashlib
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
PREFIX = "QuantStrategyResearch/"
LIMIT = 8 * 1024 * 1024  # largest input in this snapshot is under 2 MiB


def manifest(name):
    for line in (HERE / name).read_text(encoding="utf-8").splitlines():
        wanted, filename = line.split()
        if Path(filename).is_absolute() or ".." in Path(filename).parts:
            raise ValueError(f"Unexpected manifest path {filename}")
        yield filename, wanted


def stage(source, root):
    """Read only named, bounded data members. Never extract scripts or saved results."""
    archive = None if source.is_dir() else ZipFile(source)
    with archive if archive else nullcontext():
        for name, wanted in manifest("inputs.sha256"):
            if archive:
                member = PREFIX + name if PREFIX + name in archive.namelist() else name
                handle = archive.open(member)
            else:
                handle = (source / name).open("rb")
            with handle:
                data = handle.read(LIMIT + 1)
            if len(data) > LIMIT or hashlib.sha256(data).hexdigest() != wanted:
                raise ValueError(f"Input mismatch for {name}. Check snapshot and vintage.")
            output = root / name
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(data)
    print("Original historical inputs verified.", flush=True)


def pipeline(root, scripts):
    env = os.environ.copy()
    for key in ("MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        env[key] = "1"
    for script in scripts:
        print(f"Running {script}", flush=True)
        path = root / script
        subprocess.run([sys.executable, "-E", "-B", path.name], cwd=path.parent, env=env, check=True)


def check_dates(root):
    for name, label, cutoff, expected in [
        ("results/training.csv", "last_label", "cutoff", 41),
        ("results/tail_training.csv", "end", "cut", 73),
        ("base/results/vol_fits.csv", "last_label", "first_forecast", 12),
    ]:
        with (root / name).open(newline="") as f:
            rows = list(csv.DictReader(f))
        if len(rows) != expected or any(not r[label] or r[label] >= r[cutoff] for r in rows):
            raise ValueError(f"Invalid fit count or unmatured training label in {name}")
    print("Annual training cutoffs verified.", flush=True)


def check_outputs(root):
    differences = []
    for name, wanted in manifest("reference.sha256"):
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != wanted:
            differences.append(name)
    if differences:
        raise ValueError("Output differs from frozen Linux build: " + ", ".join(differences))
    print("All reference files match the original build byte for byte.", flush=True)


def reproduce(source, root, inputs_only=False):
    stage(source, root)
    if inputs_only:
        return
    # The approved code comes from the checkout, never from the data archive.
    engine = HERE / "engine"
    for folder in (Path("."), Path("base")):
        for code in (engine / folder).glob("*.py"):
            shutil.copyfile(code, root / folder / code.name)
    with ThreadPoolExecutor(max_workers=2) as executor:
        rotation = executor.submit(pipeline, root, ("models.py", "tails.py"))
        hedge = executor.submit(pipeline, root, ("base/forecasts.py", "base/hedges.py",
                                                 "hedge_update.py", "availability.py"))
        rotation.result()
        hedge.result()
    check_dates(root)
    check_outputs(root)
    subprocess.run([sys.executable, "-E", "-B", str(HERE / "verify_cv.py"),
                    "--rebuild", str(root)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Frozen input folder or QuantStrategyResearch.zip")
    parser.add_argument("--workdir", type=Path, help="Keep private results in this NEW directory")
    parser.add_argument("--inputs-only", action="store_true", help="Check input hashes without training")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O so research assertions stay enabled.")
    source = args.source.expanduser().resolve(strict=True)
    if args.workdir:
        root = args.workdir.expanduser().resolve()
        if HERE.parent in root.parents or root == HERE.parent:
            parser.error("Keep private inputs and results outside the checkout.")
        root.mkdir(parents=True, exist_ok=False)
        reproduce(source, root, args.inputs_only)
    else:
        with tempfile.TemporaryDirectory(prefix="historical-") as tmp:
            reproduce(source, Path(tmp), args.inputs_only)


if __name__ == "__main__":
    main()
