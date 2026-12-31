"""Cross-era queries on the shipped collection, using a temporary catalog."""
import pytest

from backend import catalog


@pytest.fixture(scope="module")
def records(tmp_path_factory):
    return catalog.read_catalog(runtime=tmp_path_factory.mktemp("search"))


@pytest.mark.parametrize("terms,expected", [
    (["汉代陶俑", "汉朝的陶俑", "汉代 陶俑", "汉 陶俑", "汉陶俑", "东汉时期陶俑", "东汉时期的陶俑"], {"247253"}),
    (["战国青铜器", "战国时期的青铜器", "战国 青铜器", "战国青铜", "战国 青铜", "战国铜器"], {"247219", "250965", "251843"}),
    (["商周青铜器", "商周 青铜器", "商周时期的青铜器", "商周青铜", "商周 铜器"], {"247255", "250991", "250872", "247375", "247219", "250965", "251843"}),
    (["新石器时代陶器", "新石器时代的陶器"], {"247248", "247218", "247238", "247236", "247242"}),
    (["宋代", "宋朝", "南宋代"], {"252333"}),
    (["晋代", "晋朝", "西晋"], {"247258"}),
    (["周代青铜器", "周朝 青铜器"], {"247375", "247219", "250965", "251843"}),
    (["金代", "金朝", "金代青铜器", "金 青铜器"], {"252323"}),
    (["明 金银器", "明金银器"], {"249724", "249870", "249871"}),
])
def test_dynasty_and_category(records, terms, expected):
    for query in terms:
        assert {a.id for a in records.values() if a.matches(query)} == {"nmc-" + key for key in expected}, query


def test_dynasty_does_not_capture_material_or_artifact_names(records):
    for query in ("金质", "黄金"):
        assert {a.id for a in records.values() if a.matches(query)} == {
            a.id for a in records.values() if "金" in a.material.split("、")
        }
    assert records["nmc-247230"].matches("唐三彩")
    assert not any(a.matches("青铜器商") for a in records.values())


def test_bronze_material_is_searchable_without_becoming_a_category(records):
    sword = records["nmc-247861"]
    assert sword.matches("青铜") and sword.matches("青铜剑")
    assert not sword.matches("商周 青铜")
    assert not sword.matches("商周青铜")


@pytest.mark.parametrize("query", [
    "春秋 兵器", "青铜 兵器", "春秋 青铜剑", "春秋 青铜 兵器", "春秋 兵器 青铜",
    "春秋 青铜 吴王夫差青铜剑", "春秋 青铜 “吴王夫差”青铜剑", "春秋青铜 兵器", "春秋青铜兵器",
])
def test_explicit_subject_keeps_the_bronze_material(records, query):
    assert [a.id for a in records.values() if a.matches(query)] == ["nmc-247861"]
    assert not records["nmc-247861"].matches("春秋 青铜器")


def test_material_and_subject_do_not_depend_on_word_spacing(records):
    for era in ("春秋", "春秋时期", ""):
        for left in (" ", "", "　"):
            for right in ("", " ", "\t"):
                for subject in ("兵器", "吴王夫差青铜剑"):
                    query = era + left + "青铜" + right + subject
                    assert [a.id for a in records.values() if a.matches(query)] == ["nmc-247861"], query
