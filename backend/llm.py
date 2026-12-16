import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv(Path(__file__).parent.parent / ".env")

MODEL = "gemini-3.5-flash-lite"
# 둘 중 하나라도 바꾸면 배치가 저장된 벡터를 전부 다시 만든다(글 71개 기준 조각 486개)
EMBED_MODEL = "gemini-embedding-2"
EMBED_DIM = 768
client = OpenAI(
    api_key=os.getenv("GEMINI_API_KEY") or "missing",  # 키가 없어도 게시판은 켜지게 한다
    base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
    timeout=60,
)


def chat_message(messages, **options):
    """messages 전체를 보내고 (LLM 메시지, 토큰 사용량)을 돌려준다. 메시지에는 tool 요청이 들어 있을 수 있다."""
    res = client.with_options(max_retries=0).chat.completions.create(  # 자동 재시도는 무료 한도를 더 쓴다
        model=MODEL, messages=messages, reasoning_effort="low", **options
    )
    return res.choices[0].message, res.usage


def chat(messages):
    """messages 전체를 보내고 (답변, 토큰 사용량)을 돌려준다."""
    message, usage = chat_message(messages)
    return message.content, usage


def embed(texts):
    """글 조각마다 벡터를 하나씩 돌려준다."""
    res = client.with_options(max_retries=0).embeddings.create(  # 재시도는 배치가 맡는다
        model=EMBED_MODEL, input=texts, dimensions=EMBED_DIM
    )
    return [d.embedding for d in res.data]


# 실험: python backend/llm.py
if __name__ == "__main__":
    print("[실험 1] 대화 기억")
    first = {"role": "user", "content": "내 이름은 정글이야"}
    question = {"role": "user", "content": "내 이름이 뭐야?"}
    reply, _ = chat([first])
    for label, messages in [
        ("앞 대화 없이", [question]),
        ("앞 대화 넣고", [first, {"role": "assistant", "content": reply}, question]),
    ]:
        answer, usage = chat(messages)
        print(f"- {label} (입력 {usage.prompt_tokens}토큰): {answer}")

    print("\n[실험 2] 토큰 수")
    for text in [
        "스레드는 프로세스 안에서 실행되는 작업의 단위이다.",
        "A thread is a unit of work that runs inside a process.",
    ]:
        _, u = chat([{"role": "user", "content": text}])
        print(f"- {text}")
        print(
            f"  글자 {len(text)} / 단어 {len(text.split())} / 입력 토큰 {u.prompt_tokens}"
            f" / 출력 토큰 {u.completion_tokens} / 합계 {u.total_tokens}"
        )
