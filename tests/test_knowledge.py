"""Offline acceptance against the shipped catalog. No vector store or live key is opened."""
import json

import pytest

from backend import catalog, cloud, guide


@pytest.fixture(scope="module")
def records(tmp_path_factory):
    return catalog.read_catalog(runtime=tmp_path_factory.mktemp("knowledge"))


@pytest.mark.parametrize("key,question,expected", [
    ("250991", "为什么叫四羊方尊？", ("四只羊", "一角")),
    ("247375", "鼎内的铭文记下了什么？", ("周康王", "册命")),
    ("247255", "它有几根柱足？", ("四根粗足",)),
    ("250872", "它为什么站得稳？", ("三个支点",)),
    ("247218", "鱼纹和人面怎样组合？", ("鱼头与嘴的轮廓接在一起",)),
    ("250793", "它的身体是什么形状？", ("留有缺口的环",)),
    ("247253", "他在表演什么？", ("歌唱", "动作", "扁鼓")),
    ("247230", "驼背上有几个人？", ("五人", "一位舞者", "四位乐人")),
])
def test_recommended_answers_are_supported(records, key, question, expected):
    a = records["nmc-" + key]
    answer, evidence = guide.local_answer(a, None, question)
    assert all(word in answer for word in expected), answer
    assert all(any(word in p.text for p in evidence) for word in expected)
    assert all(p.id.startswith(a.id) and p.url in {s.url for s in a.passages} for p in evidence)


def test_search_era_and_material_are_distinct(records):
    def found(q):
        return {a.id for a in records.values() if a.matches(q)}

    bronze = {a.id for a in records.values() if a.dynasty == "商" and a.category == "青铜器"}
    assert found("商代青铜器") == found("商代 青铜器") == found("商 青铜器") == bronze
    assert found("金代") == {a.id for a in records.values() if a.dynasty == "金"}
    assert found("金质") == {a.id for a in records.values() if "金" in a.material.split("、")}
    assert not found("青铜器商")


def test_period_and_usage_across_all_records(records):
    assert len(records) == 40
    for a in records.values():
        for q in ("它是哪个时期的？", "它是什么时候做的？", "哪个年代的？"):
            answer, evidence = guide.local_answer(a, None, q)
            assert answer == f"{a.name}的年代为{a.period}。"
            assert any(a.period in p.text for p in evidence)
        answer, evidence = guide.local_answer(a, None, "它有什么用途？")
        assert a.usage in answer and any(a.usage in p.text for p in evidence)


def test_part_scope_across_all_sections(records):
    assert sum(len(a.parts) for a in records.values()) == 207
    for a in records.values():
        for p in a.parts:
            answer, _ = guide.local_answer(a, p, "这个部位有多重？")
            assert "未见这个部位单独称重的记录" in answer and a.dimensions not in answer
            details, _ = guide.local_answer(a, p, "这处细节有什么特点？")
            assert p.text in details
            cause, _ = guide.local_answer(a, p, "为什么当时的人喜欢这样做？")
            assert "没有" in cause and cause != details


@pytest.mark.parametrize("key,q,expected,excluded", [
    ("252409", "正面有几只凤？", "八凤", "两只凤"),
    ("252409", "背面有几只凤凰？", "一凤", "两只凤"),
    ("252409", "整顶凤冠共有几只凤？", "九只金凤", "两只凤"),
    ("252409", "这张特写里有几只凤？", "两只凤", "八凤"),
    ("247375", "它什么时候入藏？", "1959年", "周康王时期"),
    ("247375", "铭文有多少字？", "291字", "出土"),
    ("250793", "玉龙的吻有多长？", "未见", "26厘米"),
    ("250793", "它有多重？", "未见", "26厘米"),
    ("250793", "是长吻还是短吻？", "长吻", "区分出来"),
    ("247861", "剑柄有多长？", "未见", "59.1"),
    ("247255", "它在几号展厅？", "没有", "1939"),
    ("247255", "这个纹饰有什么意义？", "没有", "纹饰为"),
    ("247255", "它和刚才那件有什么区别？", "对比", "饕餮纹"),
    ("247255", "能卖多少钱？", "没有提供市场估价", "832.84"),
])
def test_scope_and_abstentions(records, key, q, expected, excluded):
    answer, _ = guide.local_answer(records["nmc-" + key], None, q)
    assert expected in answer and excluded not in answer, answer


@pytest.mark.parametrize("key,q,expected,excluded", [
    ("250872", "它的盖有多高？", "盖高13.2厘米", "45.9"),
    ("250872", "器盖多重？", "未见", "16.7"),
    ("250872", "它有多重？", "16.7千克", "厘米"),
    ("247230", "舞俑有多高？", "舞俑高25.1厘米", "58.4"),
    ("252333", "温碗有多高？", "温碗高20.9厘米", "23.2"),
    ("252333", "注子高多少？", "注子高23.2厘米", "20.9"),
    ("247861", "剑身有多宽？", "剑身宽5厘米", "59.1"),
    ("252409", "整顶凤冠有多宽？", "未见", "5厘米"),
    ("252409", "博鬓有多宽？", "宽5厘米", "48.5"),
    ("252409", "照片里有几只凤？", "没有分析照片", "八凤"),
    ("250991", "这件文物重几公斤？", "34.6千克", "58.6"),
    ("250991", "这个部位有几克？", "未见这个部位单独称重", "34.6"),
])
def test_metric_and_object_must_both_match(records, key, q, expected, excluded):
    answer, evidence = guide.local_answer(records["nmc-" + key], None, q)
    assert expected in answer and excluded not in answer, answer
    if "未见" in expected or "没有分析" in expected:
        assert not evidence
    else:
        assert any(expected in p.text for p in evidence)


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_prompt_and_references_follow_the_question(records, monkeypatch):
    calls, prompts = [], []

    async def embed(**kwargs):
        calls.append(kwargs)
        raise AssertionError("A short local archive must not trigger a paid ranking call")

    async def chat(messages):
        prompts.append(messages[0]["content"])
        yield "测试回答"

    monkeypatch.setattr(cloud, "configured", lambda: {"embedding": True, "chat": True})
    monkeypatch.setattr(cloud, "embed", embed)
    monkeypatch.setattr(cloud, "stream_chat", chat)

    class Ready:
        def ready(self, name):
            return True

    async def run(items, q):
        a = items[0]
        visit = guide.Visit(a.id, None, comparison=tuple(i.id for i in items) if len(items) > 1 else ())
        body = guide.Question(id="test", artifact_id=a.id, question=q, chat_mode="deepseek_with_search")
        events = [p async for p in guide.guide(visit, body, items, Ready(), None, [])]
        assert events[-1].startswith("event: done"), events
        return json.loads(events[-1].split("data: ")[1])

    zun, ding = records["nmc-250991"], records["nmc-247375"]
    done = await run([zun], "它有什么用途？")
    assert not calls and zun.usage in prompts[-1] and zun.parts[-1].text not in prompts[-1]
    assert any(zun.usage in p["text"] and p["id"].startswith(zun.id) for p in done["passages"])
    done = await run([zun, ding], "哪一件更高？")
    assert len(done["passages"]) == len(done["sources"]) == 4
    for a, expected in [(zun, ["高58.6厘米", "器身高58.3厘米"]), (ding, ["通高101.9厘米", "高102厘米"])]:
        answer, evidence = guide.local_answer(a, None, "它有多高？")
        for fact, m in zip(expected, a.measurements, strict=True):
            assert fact in prompts[-1] and fact in answer
            assert any(fact == p.text and p.url == m["url"] for p in evidence)
            assert any(fact == p["text"] and p["artifact_id"] == a.id
                       and p["title"] == m["title"] and p["url"] == m["url"] for p in done["passages"])
    assert len({p["url"] for p in done["passages"]}) == 4


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("height,conclusion,ok", [
    ("58.6厘米", "口径不同，不能判断谁更高。", True),
    ("58.6 cm", "", True), ("58.6千克", "", False), ("59.6厘米", "", False),
    ("58.6厘米", "大盂鼎比四羊方尊更高。", False),
])
async def test_unverified_height_comparison_never_reaches_the_stream(records, monkeypatch, height, conclusion, ok):
    async def chat(messages):
        yield "四羊方尊，国博馆藏记高" + height
        yield "，百年国博记器身高58.3厘米。大盂鼎，国博专题记通高101.9厘米，百年国博记高102厘米。" + conclusion

    monkeypatch.setattr(cloud, "stream_chat", chat)
    a, b = records["nmc-250991"], records["nmc-247375"]
    visit = guide.Visit(a.id, None, comparison=(a.id, b.id))
    body = guide.Question(id="test", artifact_id=a.id, question="谁更高？", chat_mode="deepseek")
    events = [p async for p in guide.guide(visit, body, [a, b], None, None, [])]
    if ok:
        assert height in events[0] and events[-1].startswith("event: done")
        turn = next(iter(visit.turns.values()))
        for style in ("快速浏览", "英文"):
            async def rewrite(messages):
                if style == "英文":
                    yield ("Museum records for 四羊青铜方尊 list 58.6 cm and body height 58.3 cm. "
                           "For “盂”青铜鼎 the records give overall height 101.9 cm and height 102 cm.")
                else:
                    yield "四羊方尊高58.6厘米，器身高58.3厘米。大盂鼎通高101.9厘米，高102厘米。"

            monkeypatch.setattr(cloud, "stream_chat", rewrite)
            request = body.model_copy(update={"style": style, "rewrite_of": next(iter(visit.turns))})
            reply = [p async for p in guide.guide(visit, request, [a, b], None, turn, [])]
            assert reply[-1] == events[-1] and len(visit.turns) == 1
    else:
        assert len(events) == 1 and events[0].startswith("event: error")
        assert height not in events[0] and not visit.history and not visit.turns


def test_crown_count_tracks_the_selected_view(records):
    crown = records["nmc-252409"]
    phoenix = crown.part("nmc-252409-02")
    dragon = crown.part("nmc-252409-01")
    for q in ("这张特写里一共有几只凤？", "这张特写总共有多少只凤？", "这里共有几只凤凰？"):
        answer, rows = guide.local_answer(crown, phoenix, q)
        assert "两只凤" in answer and rows == [phoenix]
        answer, rows = guide.local_answer(crown, dragon, q)
        assert "无法" in answer and "两只凤" not in answer and "九只" not in answer and not rows
    assert "九只金凤" in guide.local_answer(crown, phoenix, "整顶冠一共有几只凤？")[0]
    assert "八凤" in guide.local_answer(crown, dragon, "正面共有几只凤？")[0]


@pytest.mark.parametrize("q", ["立耳有多重？", "后母戊鼎的双耳有多重？", "方腹重多少？", "左边的耳朵多沉？",
                                "扉棱有几公斤？", "这件文物的把手有多重？", "它的底部多重？", "鼎口重多少？",
                                "前腿有多重？", "这个装饰有多少千克？"])
def test_weight_without_preselected_detail(records, q):
    ding = records["nmc-247255"]
    answer, rows = guide.local_answer(ding, None, q)
    assert "未见这个部位单独称重" in answer and "832.84" not in answer and not rows
    for q in ("后母戊鼎有多重？", "整件重量是多少？", "它有多少千克？", "这件鼎多重？"):
        assert "832.84千克" in guide.local_answer(ding, None, q)[0]
    for q in ("它有多重？", "四羊方尊重多少", "整件有多重", "请问这件文物大概多重呢？"):
        assert "34.6千克" in guide.local_answer(records["nmc-250991"], None, q)[0]


def test_historical_age_uses_documented_period(records):
    for a in records.values():
        for q in ("它有多少年历史？", "距今多少年？", "有多少年的历史了？"):
            answer, rows = guide.local_answer(a, None, q)
            assert a.period in answer and "精确" in answer
            assert any(p.text == a.period for p in rows)


async def captured_guide(items, q, monkeypatch, draft="请核对档案。", style="普通游客"):
    prompts = []

    async def chat(messages):
        prompts.append(messages[0]["content"])
        yield draft

    monkeypatch.setattr(cloud, "stream_chat", chat)
    visit = guide.Visit(items[0].id, None, comparison=tuple(a.id for a in items) if len(items) > 1 else ())
    body = guide.Question(id="check", artifact_id=items[0].id, question=q, chat_mode="deepseek", style=style)
    events = [p async for p in guide.guide(visit, body, items, None, None, [])]
    return visit, prompts, events


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("q", ["它是什么朝代的，有什么用途？", "什么时期制作的，用来干什么？", "年代和用途是什么？"])
async def test_compound_questions_across_real_collection(records, monkeypatch, q):
    for a in records.values():
        answer, rows = guide.local_answer(a, None, q)
        _, prompts, events = await captured_guide([a], q, monkeypatch)
        done = json.loads(events[-1].split("data: ")[1])
        for fact in (a.period, a.usage):
            assert fact in answer and any(p.text == fact for p in rows)
            assert fact in prompts[0] and any(p["text"] == fact and p["url"] for p in done["passages"])


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("q", ["它多高多重？", "重量和高度各是多少？", "它有多高，重几公斤？"])
async def test_multiple_dimensions_retain_all_sources(records, monkeypatch, q):
    a = records["nmc-250991"]
    answer, rows = guide.local_answer(a, None, q)
    _, prompts, events = await captured_guide([a], q, monkeypatch)
    done = json.loads(events[-1].split("data: ")[1])
    for fact in ("高58.6厘米", "器身高58.3厘米", "重34.6千克"):
        assert fact in answer and any(fact in p.text for p in rows)
        assert fact in prompts[0] and any(fact in p["text"] for p in done["passages"])
    assert "重量" in guide.local_answer(records["nmc-250793"], None, q)[0]


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("q,fields", [
    ("比较它们的用途。", ["usage"]), ("工艺有什么不同？", ["craft"]),
    ("材质有何异同？", ["material"]), ("材质、用途和工艺有哪些差别？", ["material", "usage", "craft"]),
])
async def test_compare_field_evidence_matches_prompt(records, monkeypatch, q, fields):
    items = [records[k] for k in ("nmc-250991", "nmc-247375", "nmc-247255")]
    _, prompts, events = await captured_guide(items, q, monkeypatch)
    done = json.loads(events[-1].split("data: ")[1])
    for a in items:
        rows = [p for p in done["passages"] if p["artifact_id"] == a.id]
        assert len(rows) == len(fields)
        for field in fields:
            assert getattr(a, field) in prompts[0]
            assert any(p["id"] == f"{a.id}/field/{field}" and p["text"] == getattr(a, field)
                       and p["url"] == a.passages[0].url for p in rows)


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("q,draft,count", [
    ("谁更高？", "四羊方尊通高101.9厘米，高102厘米。大盂鼎高58.6厘米，器身高58.3厘米。", 2),
    ("谁更高？", "后者更高。", 2),
    ("相差多少厘米？", "大盂鼎比四羊方尊高43.3厘米。", 2),
    ("两者差几厘米？", "相差43.3厘米。", 2),
    ("高度有什么差别？", "四羊方尊器身高58.6厘米，高58.3厘米。大盂鼎通高101.9厘米，高102厘米。", 2),
    ("比较高度。", "四羊方尊高58.6厘米，器身高58.3厘米。大盂鼎通高101.9厘米，高102厘米。后母戊鼎高133厘米，最高。", 3),
    ("三件谁最高？", "第三件最高。", 3),
    ("哪件更矮？", "第一件最矮。", 3),
])
async def test_height_boundaries_never_publish_wrong_facts(records, monkeypatch, q, draft, count):
    items = [records[k] for k in ("nmc-250991", "nmc-247375", "nmc-247255")][:count]
    visit, _, events = await captured_guide(items, q, monkeypatch, draft)
    assert len(events) == 1 and events[0].startswith("event: error") and "chat_measurement" in events[0]
    assert not visit.history and not visit.turns


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_height_answer_uses_each_actual_source_when_comparing_three(records, monkeypatch):
    items = [records[k] for k in ("nmc-250991", "nmc-247375", "nmc-247255")]
    _, prompts, events = await captured_guide(items, "三件高度相差多少厘米？", monkeypatch)
    answer = json.loads(events[0].split("data: ")[1])["text"]
    done = json.loads(events[-1].split("data: ")[1])
    for a in items:
        rows = [p for p in done["passages"] if p["artifact_id"] == a.id]
        assert a.name in answer
        for row in rows:
            assert row["text"] in answer and row["text"] in prompts[0] and row["url"]
    assert "高133厘米" in answer and "口径" in answer and len(done["passages"]) == 5


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("style", ["英文", "快速浏览"])
async def test_height_styles_with_any_third_object(records, monkeypatch, style):
    pair = [records["nmc-250991"], records["nmc-247375"]]
    for a in records.values():
        if a in pair:
            continue
        items = [*pair, a]
        draft = "The measurement labels differ. Please refer to the records."
        _, _, events = await captured_guide(items, "谁更高？", monkeypatch, draft, style)
        answer = json.loads(events[0].split("data: ")[1])["text"]
        for item in items:
            assert item.name in answer
        if style == "快速浏览":
            assert len(answer) <= 100
            if a.id == "nmc-247230":
                assert "未列整件高度" in answer and "舞俑高25.1" not in answer
        else:
            assert "height" in answer and "58.3 cm" in answer
            for item in items:
                answer = answer.replace(item.name, "")
            assert not any("\u4e00" <= c <= "\u9fff" for c in answer)


@pytest.mark.parametrize("scope", ["这件文物", "整个凤冠", "整顶冠", "九龙九凤冠", "全冠"])
def test_explicit_whole_crown_overrides_every_detail(records, scope):
    a = records["nmc-252409"]
    for focus in [None, *a.parts]:
        answer, rows = guide.local_answer(a, focus, scope + "共有几只金凤？")
        assert "九只金凤" in answer and rows[0].text == a.summary
        assert "八凤" in guide.local_answer(a, focus, scope + "正面有几只凤？")[0]


@pytest.mark.parametrize("part", ["鼎口", "它的底部", "立耳", "后母戊鼎的双耳", "前腿", "这个装饰"])
def test_subject_persists_across_punctuation_and_resets_explicitly(records, part):
    a = records["nmc-247255"]
    for punctuation in ("", "，", "、", ", ", "："):
        q = part + punctuation + "重多少？"
        answer, rows = guide.local_answer(a, None, q)
        assert "未见这个部位单独称重" in answer and "832.84" not in answer and not rows
        combined, _ = guide.local_answer(a, None, q + "整件呢，有多高？")
        assert "未见这个部位单独称重" in combined and "高133厘米" in combined and "832.84" not in combined
    answer, _ = guide.local_answer(a, None, "整件多重，" + part + "多高？")
    assert "832.84千克" in answer and "133厘米" not in answer


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("q", [
    "它的高度和重量分别是多少？", "它的重量和高度分别是多少？", "这件文物的总重量是多少？",
    "请告诉我它究竟有多重？", "它有多高，又有多重？", "高度、重量各是多少？",
])
async def test_recorded_whole_weights_are_reachable_in_either_order(records, monkeypatch, q):
    weighted = [a for a in records.values() if "重" in a.dimensions]
    assert len(weighted) == 8
    for a in weighted:
        answer, rows = guide.local_answer(a, None, q)
        weight = next(v for v in a.dimensions.split("，") if v.startswith("重"))
        assert weight in answer and any(weight in p.text for p in rows)
        if "高" in q and "高" in a.dimensions:
            assert next(v for v in a.dimensions.split("，") if "高" in v) in answer
        _, prompts, events = await captured_guide([a], q, monkeypatch)
        done = json.loads(events[-1].split("data: ")[1])
        assert weight in prompts[0] and any(weight in p["text"] for p in done["passages"])


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("q", ["它是什么时候制作的，什么时候出土的？", "它何时出土，何时制成？",
                               "何时制作和出土？", "出土时间和制作年代分别是什么？"])
async def test_each_dated_event_keeps_its_own_field(records, monkeypatch, q):
    for a in records.values():
        answer, rows = guide.local_answer(a, None, q)
        _, prompts, events = await captured_guide([a], q, monkeypatch)
        done = json.loads(events[-1].split("data: ")[1])
        for key in ("period", "origin"):
            fact = getattr(a, key)
            assert fact in answer and any(p.text == fact for p in rows)
            assert fact in prompts[0] and any(p["id"].endswith("/" + key) for p in done["passages"])
        assert not any(p.id.endswith("/craft") for p in rows)
        _, single = guide.local_answer(a, None, "什么时候出土的？")
        assert not any(p.id.endswith("/period") for p in single)


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("q", ["大盂鼎比四羊方尊高吗？", "它们各高几厘米？", "总结异同", "它们的造型有什么不同？",
                               "它们有什么用途？", "大盂鼎的立耳多高？"])
async def test_disputed_height_guard_checks_output_for_every_prompt(records, monkeypatch, q):
    pair = [records["nmc-250991"], records["nmc-247375"]]
    for draft in ("大盂鼎比四羊方尊高43.3厘米。", "后者更高。", "四羊方尊通高101.9厘米。"):
        visit, _, events = await captured_guide(pair, q, monkeypatch, draft)
        assert len(events) == 1 and "chat_measurement" in events[0] and draft not in events[0]
        assert not visit.history and not visit.turns


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("other,q,draft,fact", [
    ("247255", "两件的立耳各有多高？", "档案未见立耳单独的高度记录。", ""),
    ("247255", "立耳，各高几厘米？", "没有单独记录。", ""),
    ("252333", "温碗有多高？", "温碗高20.9厘米。", "温碗高20.9厘米"),
    ("252333", "注子多高？", "注子高23.2厘米。", "注子高23.2厘米"),
    ("250872", "鸮尊的盖高多少？", "盖高13.2厘米。", "盖高13.2厘米"),
    ("247248", "两件的口径分别多大？", "大盂鼎口径77.8厘米，鹰形陶鼎口径23.3厘米。", "口径23.3厘米"),
    ("247255", "总结异同", "两件都是青铜鼎，造型有所不同。", ""),
    ("247255", "它们的造型有什么不同？", "一件圆腹，一件方腹。", ""),
])
async def test_height_guard_preserves_non_whole_answers(records, monkeypatch, other, q, draft, fact):
    items = [records["nmc-247375"], records["nmc-" + other]]
    visit, prompts, events = await captured_guide(items, q, monkeypatch, draft)
    assert events[-1].startswith("event: done") and visit.history[-1]["content"] == draft
    assert json.loads(events[0].split("data: ")[1])["text"] == draft
    done = json.loads(events[-1].split("data: ")[1])
    if fact:
        assert fact in prompts[0] and any(p["text"] == fact and p["artifact_id"] == items[1].id
                                          for p in done["passages"])
    if "高" in q:
        assert all("101.9" not in p["text"] and "102厘米" not in p["text"] for p in done["passages"])


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("q,draft,accepted", [
    ("总结异同", "大盂鼎的器身高为101.9厘米。", False),
    ("总结异同", "它们相差43.3厘米。", False),
    ("总结异同", "大盂鼎比四羊方尊高，无法判断是否同一年代。", False),
    ("总结异同", "两件文物的铸造工艺水平都很高。", True),
    ("总结异同", "比较高度时，应注意测量口径不同。", True),
    ("它们的造型有什么不同？", "器物较高处有纹饰。", True),
    ("它们的口径相差多少厘米？", "大盂鼎口径77.8厘米，鹰形陶鼎口径23.3厘米，相差54.5厘米。", True),
])
async def test_output_check_distinguishes_height_from_other_dimensions(records, monkeypatch, q, draft, accepted):
    other = "nmc-247248" if "口径" in q else "nmc-250991"
    items = [records["nmc-247375"], records[other]]
    visit, _, events = await captured_guide(items, q, monkeypatch, draft)
    if accepted:
        assert events[-1].startswith("event: done") and visit.history[-1]["content"] == draft
    else:
        assert len(events) == 1 and "chat_measurement" in events[0] and not visit.history


@pytest.mark.parametrize("prefix", ["这件文物的", "九龙九凤冠", "孝端皇后九龙九凤冠，", ""])
def test_explicit_view_has_priority_over_catalog_name(records, prefix):
    crown = records["nmc-252409"]
    for focus in crown.parts:
        for view in ("这张特写里", "当前局部", "这张近照中"):
            answer, rows = guide.local_answer(crown, focus, prefix + view + "有几只凤？")
            if focus.id == "nmc-252409-02":
                assert rows == [focus] and "两只凤" in answer
            else:
                assert not rows and "无法" in answer and "两只凤" not in answer
        assert "九只金凤" in guide.local_answer(crown, focus, prefix + "整顶冠共有几只凤？")[0]


@pytest.mark.parametrize("key,part", [
    ("252409", "单颗珍珠"), ("252409", "每只金凤"), ("252409", "一颗宝石"),
    ("252409", "每一条金龙"), ("252409", "一枚配饰"), ("247255", "鼎壁"),
    ("247255", "腹部"), ("247255", "内壁"), ("247255", "单个铆钉"),
    ("247255", "这件文物的附件"), ("247255", "鼎上的小挂件"), ("250991", "单只羊"),
])
def test_individual_or_unspecified_parts_never_inherit_object_weight(records, key, part):
    a = records["nmc-" + key]
    for separator in ("", "，", "："):
        answer, rows = guide.local_answer(a, None, part + separator + "有多重？")
        assert "未见这个部位单独称重" in answer and not rows
    weight = next(v for v in a.dimensions.split("，") if v.startswith("重"))
    for q in (f"{a.name}有多重？", "这件藏品一共重多少？", "请问整件文物的总重量是多少？",
              "能告诉我它大约有多少公斤吗？", "它的高度和重量分别是多少？"):
        answer, rows = guide.local_answer(a, None, q)
        assert weight in answer and any(p.text == weight for p in rows)


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("q", ["它的年代和出土时间？", "它的朝代和出土地点是什么？", "出土地点与年代？",
                               "它的出土地点、朝代分别是什么？", "它的时代及出土信息？"])
async def test_explicit_period_is_independent_of_excavation(records, monkeypatch, q):
    for a in records.values():
        answer, rows = guide.local_answer(a, None, q)
        _, prompts, events = await captured_guide([a], q, monkeypatch)
        done = json.loads(events[-1].split("data: ")[1])
        for key in ("period", "origin"):
            fact = getattr(a, key)
            assert fact in answer and any(p.id.endswith("/" + key) and p.text == fact for p in rows)
            assert fact in prompts[0] and any(p["text"] == fact for p in done["passages"])
        for single in ("它什么时候出土的？", "它的出土年代？", "它的入藏年代？"):
            _, refs = guide.local_answer(a, None, single)
            assert not any(p.id.endswith("/period") for p in refs)


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("q", ["两件的腹部各有多高？", "两件的腹部，各有多高？", "两尊鼎的鼎壁有多高？",
                               "两件的内壁高度分别是多少？", "腹部和底部各有多高？"])
async def test_no_whole_height_for_unmeasured_components(records, monkeypatch, q):
    items = [records["nmc-247375"], records["nmc-247255"]]
    for a in items:
        answer, rows = guide.local_answer(a, None, q)
        assert "未见" in answer and not rows
    draft = "没有单独的部位高度记录。"
    visit, _, events = await captured_guide(items, q, monkeypatch, draft)
    assert events[-1].startswith("event: done") and visit.history[-1]["content"] == draft
    assert all(value not in "".join(events) for value in ("101.9厘米", "102厘米", "133厘米"))


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("q", ["温碗和注子各有多高？", "注子和温碗各有多高？", "温碗、注子分别多高？",
                               "注子，温碗，各有多高？", "注子与温碗的高度分别是多少？", "温碗多高，注子多高？"])
async def test_each_named_component_has_a_separate_measurement(records, monkeypatch, q):
    vessel = records["nmc-252333"]
    expected = sorted(("温碗高20.9厘米", "注子高23.2厘米"), key=lambda fact: q.index(fact[:2]))
    answer, rows = guide.local_answer(vessel, None, q)
    assert all(fact in answer for fact in expected)
    assert [p.text for p in rows] == expected and len({p.id for p in rows}) == 2
    draft = "，".join(expected) + "。"
    visit, prompts, events = await captured_guide([records["nmc-247375"], vessel], q, monkeypatch, draft)
    assert events[-1].startswith("event: done") and visit.history[-1]["content"] == draft
    done = json.loads(events[-1].split("data: ")[1])
    assert all(fact in prompts[0] for fact in expected)
    assert [p["text"] for p in done["passages"] if p["artifact_id"] == vessel.id] == expected


def test_measured_and_unmeasured_parts_do_not_cancel_each_other(records):
    a = records["nmc-252333"]
    for q in ("温碗和壶盖各有多高？", "壶盖和温碗各有多高？"):
        answer, rows = guide.local_answer(a, None, q)
        assert "未见" in answer and "温碗高20.9厘米" in answer and [p.text for p in rows] == ["温碗高20.9厘米"]
    owl = records["nmc-250872"]
    _, rows = guide.local_answer(owl, None, "足和盖分别多高？")
    assert [p.text for p in rows] == ["足高13.2厘米", "盖高13.2厘米"]


@pytest.mark.parametrize("key,whole,part", [
    ("252409", "这个凤冠", "这只金凤"), ("250872", "这只鸮尊", "器壁"),
    ("247255", "这个文物", "内壁"), ("250991", "这个方尊", "一只羊"),
])
def test_object_topic_can_be_followed_by_a_narrower_target(records, key, whole, part):
    a = records["nmc-" + key]
    weight = next(v for v in a.dimensions.split("，") if v.startswith("重"))
    assert weight in guide.local_answer(a, None, whole + "多重？")[0]
    for prefix in (a.name + "，", "这件文物，", a.name + "的"):
        answer, rows = guide.local_answer(a, None, prefix + part + "多重？")
        assert "单独称重" in answer and not rows and weight not in answer


@pytest.mark.parametrize("metric,expected", [("有多高", 32), ("有多重", 8), ("的尺寸是多少", 40)])
def test_object_name_or_pronoun_never_becomes_a_component(records, metric, expected):
    hits = 0
    for a in records.values():
        facts = a.dimensions.split("，")
        if metric == "有多高":
            facts = [v for v in facts if v.startswith(("通高", "高", "残高"))]
        elif metric == "有多重":
            facts = [v for v in facts if v.startswith("重")]
        hits += bool(facts)
        names = [a.name, *a.aliases]
        for subject in ["这个", "那个", "这个展品", "这件文物", "它", "整件", "这件藏品", "这个器物", *names,
                        *("这个" + name for name in names), "这件" + a.name, "这只" + a.name,
                        "那件" + a.aliases[0], "请问这件文物大约", "请告诉我这个展品到底"]:
            question = subject + metric + "？"
            answer, rows = guide.local_answer(a, None, question)
            assert "部位" not in answer, (a.name, question, answer)
            assert bool(rows) == bool(facts), (a.name, question, answer)
            for fact in facts:
                assert fact in answer and any(fact in p.text for p in rows), (question, answer)
    assert hits == expected


def test_object_name_does_not_cancel_a_narrower_scope(records):
    for a in records.values():
        for p in a.parts:
            for focus, q in ((p, "这个部位有多重？"), (None, f"这个{a.name}的{p.name}有多重？"),
                             (None, f"这处{p.name}，重量是多少？"), (None, f"{p.name}有多少千克？")):
                answer, rows = guide.local_answer(a, focus, q)
                assert "单独称重" in answer and not rows, (q, answer)


@pytest.mark.parametrize("key,part", [
    ("247255", "鼎腹"), ("247375", "鼎腹"), ("247255", "鼎的腹部"), ("247255", "鼎颈"),
    ("252409", "冠上的珍珠"), ("252409", "这些珍珠"), ("252409", "凤冠上的金凤"),
    ("252409", "那个小挂件"), ("252409", "冠上的小配件"),
])
def test_local_parts_are_not_weighed_as_whole_objects(records, key, part):
    a = records["nmc-" + key]
    for prefix in ("", "这个" + a.name + "的"):
        for separator in ("", "，"):
            answer, rows = guide.local_answer(a, None, prefix + part + separator + "有多重？")
            assert "单独称重" in answer and not rows


@pytest.mark.parametrize("name", ["这顶凤冠", "凤冠", "九龙九凤冠", "这件文物", "孝端皇后九龙九凤冠"])
def test_crown_bird_count_and_weight_can_be_asked_together_or_apart(records, name):
    a = records["nmc-252409"]
    for focus in [None, *a.parts]:
        for query, count, mass in [
            ("上共有几只金凤？", True, False), ("一共有几只金凤？", True, False),
            ("的重量是多少？", False, True), ("重多少克？", False, True),
            ("有几只金凤，重量是多少？", True, True), ("有多重，上面有几只凤？", True, True),
        ]:
            answer, rows = guide.local_answer(a, focus, name + query)
            for fact, present in (("九只金凤", count), ("2320克", mass)):
                assert (fact in answer) == present, (name + query, answer)
                assert any(fact in p.text for p in rows) == present
            assert "两只凤" not in answer


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("q", ["两件的鼎腹各有多高？", "这两个鼎的鼎腹，各有多高？", "这两个鼎的颈部有多高？"])
async def test_local_height_never_triggers_whole_comparison(records, monkeypatch, q):
    items = [records["nmc-247375"], records["nmc-247255"]]
    draft = "档案未见这个部位单独的高度记录。"
    visit, prompts, events = await captured_guide(items, q, monkeypatch, draft)
    assert events[-1].startswith("event: done") and visit.history[-1]["content"] == draft
    assert all(height not in prompts[0] + "".join(events) for height in ["101.9厘米", "102厘米", "133厘米"])


@pytest.mark.parametrize("key,subject", [
    ("250991", "这只羊"), ("250991", "这只羊头"), ("250991", "那只羊角"), ("250991", "单体"),
    ("252409", "这只凤凰"), ("252409", "那只凤凰"), ("252409", "这个坠饰"),
    ("247255", "鼎的纹饰"), ("247255", "这个边沿"), ("247255", "这条细棱"), ("247255", "器口的边饰"),
    ("247375", "鼎的上缘"), ("247375", "中间那圈凸起"), ("247375", "这块没有命名的配重"),
])
def test_an_unresolved_target_cannot_borrow_a_measurement(records, key, subject):
    a = records["nmc-" + key]
    for start in ("", a.name + "的", a.aliases[0] + "，"):
        for end in ("有多重？", "多重？", "，重多少？", "的重量是多少？", "，有多高？"):
            q = start + subject + end
            answer, rows = guide.local_answer(a, None, q)
            assert "未见" in answer and not rows, (q, answer)


@pytest.mark.parametrize("key,subjects", [
    ("250872", ["这只鸮尊", "那个妇好鸮尊", "这件青铜鸮尊"]),
    ("247255", ["这个鼎", "这尊方鼎", "那件后母戊鼎"]),
    ("250991", ["这件方尊", "这个四羊方尊", "整个尊"]),
    ("252409", ["这顶冠", "这顶凤冠", "这个九龙九凤冠"]),
])
def test_recognized_nouns_take_precedence_over_classifiers(records, key, subjects):
    a = records["nmc-" + key]
    for subject in subjects:
        for end in ("有多重？", "，大约有多少公斤？", "的总重量是多少？", "的尺寸是多少？"):
            q = subject + end
            answer, rows = guide.local_answer(a, None, q)
            assert "部位" not in answer and rows and any("重" in p.text for p in rows), (q, answer)


@pytest.mark.parametrize("target", ["正面", "前面", "背面", "冠后", "整顶冠", "这张特写"])
def test_phoenix_count_word_order_is_independent_of_view(records, target):
    a = records["nmc-252409"]
    for focus in [None, *a.parts]:
        for join in ("有", "共有", "一共有", "总共有"):
            for bird in ("金凤", "凤凰", "凤"):
                for q in (f"{target}{join}几只{bird}？", f"{target}的{bird}{join}几只？",
                          f"{target}的{bird}，{join}多少只？", f"{bird}在{target}{join}几只？"):
                    answer, rows = guide.local_answer(a, focus, q)
                    if target == "这张特写":
                        if focus and focus != a.parts[1]:
                            assert not rows and "无法" in answer, (q, answer)
                        else:
                            assert rows == [a.parts[1]] and "两只凤" in answer, (q, answer)
                    else:
                        field = a.summary if target == "整顶冠" else a.warning
                        assert field in answer and rows[0].text == field, (q, answer)


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("subject", ["两个鼎的边沿", "两件文物的边缘", "两尊鼎的纹饰", "这两个鼎的边饰"])
async def test_comparison_keeps_unrecognized_subjects_local(records, monkeypatch, subject):
    items = [records["nmc-247375"], records["nmc-247255"]]
    for end in ("有多高？", "，各有多高？", "的高度分别为多少？"):
        draft = "没有单独的部位高度记录。"
        visit, prompts, events = await captured_guide(items, subject + end, monkeypatch, draft)
        assert events[-1].startswith("event: done") and visit.history[-1]["content"] == draft
        assert all(height not in prompts[0] + "".join(events) for height in ["101.9厘米", "102厘米", "133厘米"])


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("question,other,draft,accepted", [
    ("总结异同", "247375", "四羊方尊与大盂鼎的高度依次为 999、102 厘米。", False),
    ("总结异同", "247375", "高度（厘米）：前者101.9，后者58.6。", False),
    ("总结异同", "247375", "前者高度大约是101.9，后者约为58.6，单位均为厘米。", False),
    ("总结异同", "247375", "按高度排序，四羊方尊居首。", False),
    ("总结异同", "247375", "高度的数据如下：999、102厘米。", False),
    ("总结异同", "247375", "两者的高度记录不同，不宜按高度排序。", True),
    ("总结异同", "247375", "两件高度口径不同，不排序。", True),
    ("总结异同", "247375", "两件的高度不能直接比较。", True),
    ("总结异同", "247375", "两件高度排序的结果是四羊方尊第一。", False),
    ("总结异同", "247375", "这两件文物都具有很高的艺术价值。", True),
    ("总结异同", "247375", "按年代排序，前者较早。", True),
    ("温碗有多高？", "252333", "注子高20.9厘米。", False),
    ("温碗有多高？", "252333", "注子的高度为20.9厘米。", False),
    ("温碗有多高？", "252333", "注子，20.9厘米。", False),
    ("温碗有多高？", "252333", "茶杯高20.9厘米。", False),
    ("温碗有多高？", "252333", "后者高20.9厘米。", False),
    ("温碗有多高？", "252333", "温碗，20.9厘米。", True),
    ("温碗有多高？", "252333", "它的高度约为20.9厘米。", True),
    ("注子有多高？", "252333", "温碗高23.2厘米。", False),
    ("注子有多高？", "252333", "注子高23.2厘米。", True),
    ("注子有多高？", "252333", "它高23.2厘米。", True),
    ("总结异同", "247375", "前者通高101.9，后者高58.6，单位均为厘米。", False),
    ("总结异同", "247375", "四羊方尊和大盂鼎分别高999和102厘米。", False),
    ("总结异同", "247375", "前者通高101.9公分，后者高58.6公分。", False),
    ("总结异同", "247375", "前者通高一百零一点九厘米，后者高五十八点六厘米。", False),
    ("总结异同", "247375", "前者略高。", False),
    ("总结异同", "247375", "前者稍矮一点。", False),
    ("总结异同", "247375", "前者高58.6公分，后者通高101.9公分。", True),
    ("总结异同", "247375", "两件的工艺水平都很高，纹饰各有特点。", True),
    ("温碗有多高？", "252333", "高20.9厘米。", True),
    ("温碗有多高？", "252333", "它高20.9厘米。", True),
    ("温碗有多高？", "252333", "高0.9厘米。", False),
    ("温碗有多高？", "252333", "20.9厘米。", True),
    ("温碗有多高？", "252333", "0.9厘米。", False),
    ("温碗有多高？", "252333", "温碗是23.2厘米。", False),
    ("温碗有多高？", "252333", "高23.2厘米。", False),
    ("温碗和注子各有多高？", "252333", "它高20.9厘米。", False),
    ("总结异同", "247375", "前者通高101.9厘米，后者高58.6厘米。", False),
    ("总结异同", "247375", "前者高58.6厘米，后者通高101.9厘米。", True),
    ("总结异同", "247375", "第一件高102厘米，第二件高58.6厘米。", False),
    ("总结异同", "247375", "前者高一些。", False),
    ("总结异同", "247375", "它们的高度差为四十三点三厘米。", False),
    ("总结异同", "247375", "两件的高度相差四十三点三厘米。", False),
    ("总结异同", "247375", "它们的高度口径不同，无法计算差值。", True),
    ("温碗有多高？", "252333", "温碗的高度为0.9厘米。", False),
    ("温碗有多高？", "252333", "温碗的高度为20.9厘米。", True),
    ("温碗和注子各有多高？", "252333", "温碗高23.2厘米，注子高20.9厘米。", False),
])
async def test_disputed_claim_owner_and_complete_numbers(records, question, other, draft, accepted, monkeypatch):
    items = [records["nmc-250991"], records["nmc-" + other]]
    visit, _, events = await captured_guide(items, question, monkeypatch, draft)
    if accepted:
        assert events[-1].startswith("event: done") and visit.history[-1]["content"] == draft
    else:
        assert len(events) == 1 and "chat_measurement" in events[0]
        assert not visit.history and not visit.turns


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("join_question", ["，", ""])
@pytest.mark.parametrize("join_answer", ["，", "。"])
async def test_diameter_difference_across_sentences(records, monkeypatch, join_question, join_answer):
    pair = [records["nmc-247375"], records["nmc-247248"]]
    question = f"它们的口径{join_question}相差多少厘米？"
    draft = f"大盂鼎口径77.8厘米，鹰形陶鼎口径23.3厘米{join_answer}相差54.5厘米。"
    visit, _, events = await captured_guide(pair, question, monkeypatch, draft)
    assert events[-1].startswith("event: done") and visit.history[-1]["content"] == draft
    assert "101.9" not in events[-1]
