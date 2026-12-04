import chromadb
from config.settings import VECTORSTORE_DIR
from services.embedding_service import embed

def _collection(uid):
    VECTORSTORE_DIR.mkdir(parents=True,exist_ok=True)
    client=chromadb.PersistentClient(path=str(VECTORSTORE_DIR))
    return client.get_or_create_collection("student_"+str(uid),metadata={"hnsw:space":"cosine"})

def index_document(uid,doc_id,pages):
    parts=[]
    for page,text in pages:
        for start in range(0,len(text),950): parts.append((page,text[start:start+950]))
    col=_collection(uid)
    ids=[f"doc{doc_id}_chunk{i}" for i in range(len(parts))]
    col.upsert(ids=ids,documents=[x[1] for x in parts],metadatas=[{"document_id":doc_id,"page":x[0]} for x in parts],embeddings=embed([x[1] for x in parts]))

def search(uid,doc_id,question,k=5):
    col=_collection(uid)
    if col.count()==0: return ""
    result=col.query(query_embeddings=embed([question]),n_results=min(k,col.count()),where={"document_id":doc_id})
    docs=result.get("documents",[[]])[0]; metas=result.get("metadatas",[[]])[0]
    return "\n\n".join(f"[Page {m['page']}] {d}" for d,m in zip(docs,metas))

def remove_document(uid,doc_id):
    col=_collection(uid)
    col.delete(where={"document_id":doc_id})
