from evals.split import choose, exclude_gold


def row(key, title, in_scope=True, text=None):
    text = text or f"text of {key}"
    fields = {"posting_key": key, "title": title, "company": "acme", "description": text}
    missing = {"location": None, "workplace_type": None, "salary_text": None}
    return fields | missing | {"is_in_scope": in_scope}


def test_gold_respects_quotas_and_skips_copies_of_a_job():
    rows = [row("1", "ML Engineer"), row("2", "ml  engineer"), row("3", "Data Engineer")]
    rows += [row("4", "Analyst", False), row("5", "Scientist", False), row("6", "Data Lead")]
    assert [p.posting_key for p in choose(rows, 2, 1)] == ["1", "3", "4"]


def test_training_never_contains_a_gold_job_even_in_another_city():
    [gold] = choose([row("1", "ML Engineer")], 1, 0)
    others = choose([row("2", "ML ENGINEER"), row("3", "Data Engineer")], 2, 0)
    assert [p.posting_key for p in exclude_gold(others, [gold])] == ["3"]


def test_training_never_contains_a_gold_text_under_another_title():
    [gold] = choose([row("1", "ML Engineer", text="same")], 1, 0)
    others = choose([row("2", "Data Engineer", text="same")], 1, 0)
    assert exclude_gold(others, [gold]) == []


def test_near_copy_under_another_title_is_excluded():
    text = " ".join(f"word{i}" for i in range(100))
    [gold] = choose([row("1", "Data Scientist", text=text)], 1, 0)
    near = row("2", "Analytics Lead", text=text.replace("word50 ", "changed "))
    other = row("3", "Data Engineer", text=text.replace("word", "term"))
    allowed = exclude_gold(choose([near, other], 2, 0), [gold])
    assert [p.posting_key for p in allowed] == ["3"]
