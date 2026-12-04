import streamlit as st

@st.cache_resource(show_spinner="Loading the local study search model…")
def model():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer("all-MiniLM-L6-v2")

def embed(texts): return model().encode(texts,normalize_embeddings=True).tolist()
