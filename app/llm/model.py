import os

from langchain.chat_models import init_chat_model

# 앞에서부터 시도하고, 실패하면 다음 모델로 넘어간다. 모두 무료 등급이 있다.
GEMINI_MODELS = ("gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite")
GPT_MODEL = "gpt-5.6-luna"
# 과부하인 모델에 오래 매달리지 않고 다음 모델로 넘어가기 위한 상한(초).
TIMEOUT_SECONDS = 15


def get_model(schema):
    """schema 형식으로 답하는 모델을 대체 순서까지 묶어 반환한다."""
    models = []
    if os.environ.get("USE_GPT") != "1":
        models = [
            init_chat_model(
                model=name,
                model_provider="google_genai",
                thinking_level="low",
                timeout=TIMEOUT_SECONDS,
                max_retries=1,  # 1 = 재시도 없음 (0은 SDK 기본값으로 해석된다)
            )
            for name in GEMINI_MODELS
        ]
    if not models or os.environ.get("OPENAI_API_KEY"):
        models.append(
            init_chat_model(
                model=GPT_MODEL,
                model_provider="openai",
                timeout=TIMEOUT_SECONDS,
                max_retries=1,
            )
        )

    first, *rest = [model.with_structured_output(schema) for model in models]
    return first.with_fallbacks(rest) if rest else first
