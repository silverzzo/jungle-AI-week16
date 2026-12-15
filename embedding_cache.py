"""Exact-text embedding cache shared by the two board indexes."""
from hashlib import sha256


def cached_embeddings(collection, model, dimensions, texts, generate):
    keys = {text: f"{model}/{dimensions}/{sha256(text.encode()).hexdigest()}" for text in texts}
    hits = {row["_id"]: row["vector"] for row in collection.find({"_id": {"$in": list(keys.values())}})}
    missing = [text for text, key in keys.items() if key not in hits]
    if missing:
        for text, raw in zip(missing, generate(missing), strict=True):
            key = keys[text]
            collection.update_one({"_id": key}, {"$setOnInsert": {"vector": raw}}, upsert=True)
            hits[key] = raw
    return [hits[keys[text]] for text in texts]
