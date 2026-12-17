# embeddings.py

from sentence_transformers import SentenceTransformer

from config import EMBEDDING_MODEL, EMBEDDING_REVISION, EMBEDDING_DEVICE

# float32 on CPU: bfloat16 is slow on most CPUs.
model = SentenceTransformer(
    EMBEDDING_MODEL,
    revision=EMBEDDING_REVISION,
    device=EMBEDDING_DEVICE,
    model_kwargs={"dtype": "float32"} if EMBEDDING_DEVICE == "cpu" else {},
)


def embed(texts):
    vectors = model.encode(texts, normalize_embeddings=True)
    return vectors.tolist()
