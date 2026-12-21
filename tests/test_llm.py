import pytest

from examtutor.items import make_item
from examtutor.llm import MockLLM, ProviderError, get_provider, hint, rewrite_stem, step_hint
from examtutor.validate import answer_leaks, check_rewrite


def test_mock_rewrite_is_accepted():
    item = make_item("ratio", 2, 1)
    rw = rewrite_stem(item, MockLLM(), "football")
    assert rw.accepted and rw.stem.endswith(item.stem) and rw.stem != item.stem


def test_rewrite_that_changes_a_number_is_rejected(fake_llm):
    item = make_item("percent", 2, 3)
    bad = item.stem.replace(item.stem.split()[2], "999", 1)
    rw = rewrite_stem(item, fake_llm(rewrite=bad), "market")
    assert not rw.accepted and rw.stem == item.stem
    assert "numbers changed" in rw.problems[0]


def test_rewrite_in_english_is_rejected():
    assert "rewrite is not in Georgian" in check_rewrite("რისი ტოლია 80-ის 15%?", "What is 15% of 80?")


def test_solver_catches_a_flipped_question(fake_llm):
    item = make_item("quadratic", 3, 2)  # asks for the larger root
    flipped = item.stem.replace("უდიდესი", "უმცირესი")
    assert check_rewrite(item.stem, flipped) == []  # the deterministic guard cannot see this
    wrong = next(o.label for o in item.options if o.misconception == "smaller_root")
    rw = rewrite_stem(item, fake_llm(rewrite=flipped), "village", solver=fake_llm(solve=wrong))
    assert not rw.accepted and "solver picked" in rw.problems[0]
    ok = rewrite_stem(item, fake_llm(rewrite=item.stem + " "), "village", solver=fake_llm(solve=item.correct_label))
    assert ok.accepted


def test_bank_items_are_not_rewritten():
    assert not rewrite_stem(make_item("verbal_analogy", 2, 0), MockLLM()).accepted


def test_answer_leak_guard():
    item = make_item("percent", 2, 0)
    assert answer_leaks(f"ბოლოს მიიღებთ {item.answer}-ს.", item)
    assert answer_leaks(f"სწორი ვარიანტია {item.correct_label}.", item)
    assert not answer_leaks("დაიწყეთ პროცენტის გამოთვლით.", item)


def test_leaky_model_hint_falls_back_to_steps(fake_llm):
    item = make_item("pythagoras", 2, 4)
    text, source = hint(item, 1, fake_llm(hint=f"პასუხია {item.answer}"))
    assert source == "steps" and not answer_leaks(text, item)
    text, source = hint(item, 1, fake_llm(hint="რომელი თეორემა აკავშირებს მართკუთხა სამკუთხედის გვერდებს?"))
    assert source == "fake:model"


def test_step_hints_never_contain_the_answer():
    for skill in ("linear_equation", "fractions", "probability", "work_rate"):
        for seed in range(40):
            item = make_item(skill, 2, seed)
            for level in (1, 2, 3):
                assert not answer_leaks(step_hint(item, level), item)


def test_provider_parsing(monkeypatch):
    assert get_provider(None).name == "mock"
    assert get_provider("ollama:llama3.1").name == "ollama:llama3.1"
    assert get_provider("anthropic:claude-haiku-4-5").name == "anthropic:claude-haiku-4-5"
    with pytest.raises(ProviderError):
        get_provider("nope:model")
    with pytest.raises(ProviderError):
        get_provider("openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ProviderError, match="OPENAI_API_KEY"):
        get_provider("openai:gpt-4o-mini").complete("s", "u")
    with pytest.raises(ProviderError):
        MockLLM().complete("other system prompt", "u")
