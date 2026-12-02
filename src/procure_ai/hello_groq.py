from groq import Groq

from procure_ai.config import settings

client = Groq(api_key=settings.groq_api_key)
r = client.chat.completions.create(
    model=settings.groq_model,
    messages=[{"role": "user", "content": "Say hello in one sentence"}],
)
print(r.choices[0].message.content)