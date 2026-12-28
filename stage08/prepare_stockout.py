"""Apply the approved stockout enrichment and export the mentor submission.

From the project root, run python -B -m stage08.prepare_stockout.
This postprocessing step can be repeated after the weekly build or CSV export.
"""
import csv
import hashlib
import io
import json
import os
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.csv as arrow_csv
import pyarrow.parquet as pq

KEY = ["style_id", "store_id", "week_id"]
FIELD = "days_out_of_stock"
SEASONS = ("SS17", "AW17", "SS18", "AW18", "SS19", "AW19")
EXPECTED = {"0": 1671951, "7": 100537, "NULL": 75788}
METHOD = (
    "Under receipt-before-demand ordering and zero returns and other movements, "
    "assign 0 if opening and closing stock are positive. Assign 7 for a full active "
    "week with zero opening stock, receipts, sales and closing stock. Otherwise leave blank."
)
LIMIT = (
    "Modeled duration, with no daily receipt or depletion timing. "
    "75,788 durations are unknown (4.10%). Valid range 0 to 7."
)
SOURCE = "FACT_INVENTORY weekly stock flows and FACT_WEEKLY_SALES units_sold and units_returned"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_csv(path, schema):
    return arrow_csv.read_csv(path, convert_options=arrow_csv.ConvertOptions(
        column_types=schema, null_values=[""], strings_can_be_null=True,
        quoted_strings_can_be_null=False,
    ))


def derive(inventory, sales, weeks):
    frame = inventory.select(KEY + ["opening_stock_units", "closing_stock_units",
                                   "units_received", "other_stock_movements"]).to_pandas()
    quantities = sales.select(KEY + ["units_sold", "units_returned"]).to_pandas()
    joined = frame.merge(quantities, on=KEY, validate="1:1", how="left", indicator=True)
    assert len(joined) == len(inventory) == len(sales) and joined["_merge"].eq("both").all()
    assert joined[KEY].equals(frame[KEY])
    opening, closing, receipts, sold = (joined[name] for name in (
        "opening_stock_units", "closing_stock_units", "units_received", "units_sold"
    ))
    assert (opening + receipts - sold + joined.other_stock_movements).eq(closing).all()
    assert joined[["opening_stock_units", "closing_stock_units", "units_received",
                   "units_sold"]].ge(0).all().all()
    assert joined.other_stock_movements.eq(0).all() and joined.units_returned.eq(0).all()
    assert joined.week_id.isin(weeks.index).all()
    assert (weeks.week_end_date - weeks.week_start_date).dt.days.eq(6).all()
    zero = (opening.gt(0) & closing.gt(0)).to_numpy()
    seven = (opening.eq(0) & receipts.eq(0) & sold.eq(0) & closing.eq(0)).to_numpy()
    values = pa.array(np.where(seven, 7, 0), mask=~(zero | seven), type=pa.int64())
    field = inventory.schema.field(FIELD)
    assert field.nullable and field.type == pa.int64()
    result = inventory.set_column(inventory.schema.get_field_index(FIELD), field, values)
    assert result.schema == inventory.schema
    return result, {"0": int(zero.sum()), "7": int(seven.sum()), "NULL": values.null_count}


def update_documents(folder, stage, schemas, missing, parent=False):
    names = ["attribute_provenance.csv", "dataset_dictionary.csv"]
    for name in names:
        with (folder / name).open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            columns = list(reader.fieldnames)
            rows = list(reader)
        if not parent:
            assert len(rows) == 73
            assert {(row["entity"], row["attribute"]): row["data_type"] for row in rows} == schemas
            if name == "dataset_dictionary.csv":
                columns = list(dict.fromkeys(columns + ["nullable", "limitations"]))
                for row in rows:
                    key = row["entity"], row["attribute"]
                    row["nullable"] = "Yes" if missing[key] else "No"
                    row["limitations"] = {
                        ("DIM_STORE", "store_code"): "Blank for simulated online store 1000.",
                        ("DIM_STORE", "city_name"): "Modeled city. Blank for simulated online store 1000.",
                    }.get(key, "Subject to the scenario scope described in the README.")
        target = [row for row in rows if row["entity"].upper() == "FACT_INVENTORY"
                  and row["attribute"] == FIELD and (not parent or row["layer"] == "synthetic")]
        assert len(target) == 1
        row = target[0]
        if parent:
            row.update(method="Infer 0 or 7 stockout days from the modeled weekly ledger",
                       missing_handling=LIMIT)
            if name == "attribute_provenance.csv":
                row.update(origin="Synthetic-dependent", source=SOURCE, formula=METHOD,
                           missing_count="75788", limitation=LIMIT)
        else:
            row.update(description="Inferred number of days without stock during the modeled merchant week",
                       data_source=SOURCE, generation_method_or_formula=METHOD,
                       provenance_classification="Synthetic-dependent")
            if name == "attribute_provenance.csv":
                row.update(missing_count="75788", missing_value_handling=LIMIT,
                           provenance_notes="Attribute-level origin is Synthetic-dependent. Unknown is a value-level availability status.")
                classes = Counter(item["provenance_classification"] for item in rows)
            else:
                row.update(nullable="Yes", limitations=LIMIT)
        output = stage / name
        with output.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
        with output.open(encoding="utf-8", newline="") as stream:
            assert list(csv.DictReader(stream)) == rows
    if not parent:
        readme = (folder / "README.md").read_text(encoding="utf-8")
        start = readme.index("| Classification |")
        end = readme.index("\n## Validation", start)
        header = "| Classification | Attributes | Share |\n|---|---:|---:|\n"
        lines = "".join(f"| {label} | {classes[label]} | {classes[label]/73:.2%} |\n" for label in (
            "Original", "Derived", "Synthetic", "Synthetic-dependent", "Mixed", "Unknown"))
        details = (
            "\nClassification describes the origin of the attribute. Original values come from Visuelle 2.0. "
            "Derived values use original inputs alone. Synthetic values are configured or simulated. "
            "Synthetic-dependent values rely on modeled inputs. Mixed fields contain original and synthetic values. "
            "Unknown values lack sufficient evidence. Percentages are rounded independently.\n\n"
            "## Stockout duration and expected blanks\n\n"
            f"{METHOD}\n\n"
            "The nullable integer field contains 1,671,951 zero-day records and 100,537 seven-day records. "
            "The remaining 75,788 values (4.10%) are blank. Of these, 22,672 started with zero stock and received units, "
            "and 53,116 started with positive stock and ended depleted. The weekly model does not establish the "
            "day of receipt or depletion. The durations are scenario inferences. Store 1000 also has blank store_code "
            "and city_name.\n\n"
            "The merchant calendar, INR prices, store geography and price response are scenario assumptions. "
            "Use these results for scenario analysis. Causal elasticity and actual financial performance cannot "
            "be inferred from these simulated transactions.\n"
        )
        (stage / "README.md").write_text(readme[:start] + header + lines + details + readme[end:], encoding="utf-8")
        return dict(classes)


def publish(staged, destination):
    try:
        os.replace(staged, destination)
    except PermissionError:
        if not destination.is_file():
            raise
        import shutil
        # Some Windows volumes allow writing an existing file but deny replacement.
        with staged.open("rb") as source, destination.open("r+b") as target:
            shutil.copyfileobj(source, target)
            target.truncate()
            target.flush()
            os.fsync(target.fileno())


def main(root):
    base = root / "data/final_dataset"
    submission = base / "synthetic_csv"
    archive = root / "Threadline_Hybrid_Dataset.zip"
    report = root / "reports/stage_09/stockout_update_validation.json"
    paths = sorted((base / "synthetic").rglob("*.parquet"))
    protected = list((base / "historical").rglob("*.parquet")) + list((base / "historical_csv").rglob("*.csv"))
    protected += list((base / "supporting").rglob("*.parquet")) + [p for p in (root / "visuelle2").iterdir() if p.is_file()]
    baseline = {p: digest(p) for p in paths + list(submission.rglob("*")) + protected
                if p.is_file()}
    for p in [archive, base / "manifest.json", base / "attribute_provenance.csv", base / "dataset_dictionary.csv"]:
        if p.exists():
            baseline[p] = digest(p)
    weeks = pq.read_table(base / "synthetic/dim_season_week.parquet").to_pandas(date_as_object=False).set_index("week_id")
    assert len(paths) == 35 and len(weeks) == 156 and weeks.index.is_unique
    changes, stats, schemas, missing, season_counts = {}, {}, {}, {}, {}
    allowed_docs = {"README.md", "attribute_provenance.csv", "dataset_dictionary.csv"}
    with TemporaryDirectory(prefix=".stockout-", dir=root) as scratch:
        stage = Path(scratch)
        content = {}
        before_values = Counter()
        for path in paths:
            rel = path.relative_to(base / "synthetic")
            entity = rel.parts[0] if len(rel.parts) > 1 else rel.stem
            csv_path = submission / rel.with_suffix(".csv")
            table = pq.read_table(path)
            prior = read_csv(csv_path, table.schema)
            if entity == "fact_inventory":
                assert table.drop([FIELD]).equals(prior.drop([FIELD]))
                for entry in table[FIELD].value_counts().to_pylist():
                    value = entry["values"]
                    before_values["NULL" if value is None else str(value)] += entry["counts"]
                result, summary = derive(table, pq.read_table(base / "synthetic/fact_weekly_sales" / rel.name),
                                         weeks[weeks.season_id.eq(rel.stem)])
                season_counts[rel.stem] = summary
                assert table.drop([FIELD]).equals(result.drop([FIELD]))
                for original, staged, equals in (
                    (path, stage / path.name, table.equals(result)),
                    (csv_path, stage / csv_path.name, prior.equals(result)),
                ):
                    if equals:
                        continue
                    if original.suffix == ".parquet":
                        pq.write_table(result, staged, compression="zstd")
                        assert pq.read_table(staged).equals(result)
                    else:
                        arrow_csv.write_csv(result, staged)
                        assert read_csv(staged, result.schema).equals(result)
                    changes[original] = staged
                table = result
            else:
                assert table.equals(prior)
            actual_csv = changes.get(csv_path, csv_path)
            content[csv_path.relative_to(submission).as_posix()] = actual_csv
            assert len(table) + 1 <= 1048576
            summary = stats.setdefault(entity, dict(rows=0, files=0, attributes=len(table.schema), bytes=0, null_cells=0))
            summary["rows"] += len(table)
            summary["files"] += 1
            summary["bytes"] += actual_csv.stat().st_size
            for field in table.schema:
                key = entity.upper(), field.name
                assert schemas.setdefault(key, str(field.type)) == str(field.type)
                missing[key] = missing.get(key, 0) + table[field.name].null_count
                summary["null_cells"] += table[field.name].null_count
        assert set(season_counts) == set(SEASONS)
        assert {k: sum(s[k] for s in season_counts.values()) for k in EXPECTED} == EXPECTED
        assert len(stats) == 10 and len(schemas) == 73 and sum(s["rows"] for s in stats.values()) == 5999576
        assert {p.relative_to(submission).as_posix() for p in submission.rglob("*") if p.is_file()} == set(content) | allowed_docs
        classes = update_documents(submission, stage, schemas, missing)
        for name in allowed_docs:
            changes[submission / name] = content[name] = stage / name
        parent_stage = stage / "parent"
        parent_stage.mkdir()
        update_documents(base, parent_stage, schemas, missing, parent=True)
        for name in ("attribute_provenance.csv", "dataset_dictionary.csv"):
            changes[base / name] = parent_stage / name
        manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
        for original, staged in changes.items():
            if base in original.parents and submission not in original.parents:
                manifest["files"][original.relative_to(base).as_posix()] = digest(staged)
        manifest["implementation"]["stage08/prepare_stockout.py"] = digest(Path(__file__))
        staged_manifest = stage / "manifest.json"
        staged_manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        changes[base / "manifest.json"] = staged_manifest
        staged_archive = stage / archive.name
        with ZipFile(staged_archive, "w", ZIP_DEFLATED, compresslevel=6) as out:
            for name, p in sorted(content.items()):
                out.write(p, "synthetic_csv/" + name)
        with ZipFile(staged_archive) as out:
            assert len(out.namelist()) == 38 and out.testzip() is None
            for name, p in content.items():
                with out.open("synthetic_csv/" + name) as f:
                    assert hashlib.file_digest(f, "sha256").hexdigest() == digest(p)
        changes[archive] = staged_archive
        expected = {p: digest(f) for p, f in changes.items()}
        assert all(digest(p) == h for p, h in baseline.items())
        import shutil
        backups = {}
        published = []
        try:
            for i, (p, f) in enumerate(changes.items()):
                if p.exists():
                    backup = stage / f"backup-{i}"
                    shutil.copy2(p, backup)
                    backups[p] = backup
                published.append(p)
                publish(f, p)
            assert all(digest(p) == expected.get(p, h) for p, h in baseline.items())
            assert all(digest(p) == h for p, h in expected.items())
            assert {p.relative_to(base).as_posix(): digest(p) for p in base.rglob("*")
                    if p.is_file() and p.name != "manifest.json"
                    and p.relative_to(base).parts[0] not in {"synthetic_csv", "historical_csv"}} == manifest["files"]
            result = dict(stockout_before=before_values, stockout_after=EXPECTED, by_season=season_counts,
                          provenance=classes, entities=stats, archive_bytes=archive.stat().st_size,
                          archive_sha256=expected[archive], checksums={
                              p.relative_to(root).as_posix(): dict(before=h, after=expected.get(p, h))
                              for p, h in baseline.items() if p in changes or p in paths or submission in p.parents},
                          protected_files_verified=sum(p not in changes for p in baseline))
            staged_report = stage / "report.json"
            staged_report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            os.replace(staged_report, report)
            print(json.dumps({k:v for k,v in result.items() if k != "checksums"}, indent=2))
        except BaseException:
            for p in reversed(published):
                if p in backups:
                    if not p.exists() or digest(backups[p]) != digest(p):
                        publish(backups[p], p)
                elif p.exists():
                    p.unlink()
            raise


if __name__ == "__main__":
    main(Path(__file__).resolve().parents[1])

