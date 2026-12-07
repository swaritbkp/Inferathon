import json
import pathlib

from jsonschema import Draft202012Validator


def test_all_schemas_are_valid():
    for p in (pathlib.Path(__file__).resolve().parents[1] / "schemas").glob("*.schema.json"):
        Draft202012Validator.check_schema(json.loads(p.read_text(encoding="utf-8")))
