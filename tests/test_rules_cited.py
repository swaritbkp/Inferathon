import pathlib

import yaml

REQUIRED = {"id", "what", "severity", "source_url", "source_title", "read_on", "official", "confidence"}


def test_every_rule_is_cited():
    for p in (pathlib.Path(__file__).resolve().parents[1] / "rules" / "claims").glob("*.yaml"):
        for r in yaml.safe_load(p.read_text(encoding="utf-8")):
            missing = REQUIRED - r.keys()
            assert not missing, f"{p.name}:{r.get('id')} missing {missing}"
