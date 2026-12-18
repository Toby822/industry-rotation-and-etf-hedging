"""Read rectangular replay inputs without silently discarding cells."""
import csv


def read_rows(path, required):
    with open(path, encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file, strict=True)
        try:
            names = [name.strip() for name in next(reader, [])]
            if not names or not all(names):
                raise ValueError("Expected a non-empty CSV header for every column")
            if len(set(names)) != len(names):
                raise ValueError("Duplicate CSV header names")
            missing = sorted(set(required) - set(names))
            if missing:
                raise ValueError("Missing CSV columns: " + ", ".join(missing))
            rows = []
            for fields in reader:
                if not fields:
                    continue
                if len(fields) != len(names):
                    raise ValueError(f"CSV line {reader.line_num} has {len(fields)} fields, "
                                     f"expected {len(names)}")
                rows.append(dict(zip(names, fields)))
            return rows
        except csv.Error as exc:
            raise ValueError(f"Invalid CSV at line {reader.line_num}: {exc}") from exc
