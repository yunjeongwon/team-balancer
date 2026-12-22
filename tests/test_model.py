import pytest

from app.llm import model as model_mod


class _Fake:
    def __init__(self, name, failing, kwargs):
        self.name, self.failing, self.kwargs = name, failing, kwargs

    def with_structured_output(self, schema):
        from langchain_core.runnables import RunnableLambda

        def answer(_):
            if self.name in self.failing:
                raise RuntimeError(self.name)
            return self.name

        return RunnableLambda(answer)


@pytest.fixture
def created(monkeypatch):
    models, failing = [], set()

    def fake_init(model, model_provider, **kwargs):
        models.append(_Fake(model, failing, kwargs))
        return models[-1]

    monkeypatch.setattr(model_mod, "init_chat_model", fake_init)
    monkeypatch.delenv("USE_GPT", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    return models, failing


@pytest.mark.parametrize(
    "failed, expected",
    [
        (0, "gemini-3.8-flash"),
        (1, "gemini-3.6-flash"),
        (2, "gemini-3.5-flash-lite"),
        (3, model_mod.GPT_MODEL),
    ],
)
def test_falls_back_in_order(created, failed, expected):
    _, failing = created
    failing.update(model_mod.GEMINI_MODELS[:failed])

    assert model_mod.get_model(dict).invoke("x") == expected


def test_each_model_gives_up_quickly(created):
    models, _ = created
    model_mod.get_model(dict)

    assert all(m.kwargs["max_retries"] == 1 and m.kwargs["timeout"] == 15 for m in models)


def test_gpt_is_skipped_without_key(created, monkeypatch):
    models, _ = created
    monkeypatch.delenv("OPENAI_API_KEY")
    model_mod.get_model(dict)

    assert [m.name for m in models] == list(model_mod.GEMINI_MODELS)


def test_use_gpt_forces_gpt_only(created, monkeypatch):
    models, _ = created
    monkeypatch.setenv("USE_GPT", "1")
    model_mod.get_model(dict)

    assert [m.name for m in models] == [model_mod.GPT_MODEL]
