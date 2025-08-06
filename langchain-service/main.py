from flask import Flask, request, jsonify
from langchain_community.vectorstores import FAISS
from langchain_community.document_loaders import PyPDFLoader
from langchain.chains import RetrievalQA
from langchain_community.chat_models import ChatOpenAI
from langchain_community.llms import LlamaCpp
from langchain.embeddings import OpenAIEmbeddings
from langchain_community.embeddings import HuggingFaceEmbeddings
import os
import logging

# ---------------------- Setup ---------------------- #

app = Flask(__name__)
vectorstore = None
llm_model = None
embedding_model = None

# Toggle this to True if using OpenAI
USE_OPENAI = False
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")

# LLaMA Model File Path
LLAMA_PATH = os.path.join(os.path.dirname(__file__), "mistral-7b-instruct-v0.1.Q4_K_M.gguf")
if not os.path.exists(LLAMA_PATH):
    print(f"[ERROR] LLaMA model file not found at: {LLAMA_PATH}")
    exit(1)

# Logging: Only show errors
logging.basicConfig(level=logging.ERROR, format='[%(levelname)s] %(message)s')

# ------------------ Model Initialization ------------------ #

def initialize_models():
    global llm_model, embedding_model

    if USE_OPENAI:
        os.environ["OPENAI_API_KEY"] = OPENAI_API_KEY
        embedding_model = OpenAIEmbeddings()
        llm_model = ChatOpenAI(model_name="gpt-3.5-turbo")
        print("[INFO] OpenAI model initialized")
    else:
        embedding_model = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")
        llm_model = LlamaCpp(
            model_path=LLAMA_PATH,
            temperature=0.7,
            max_tokens=512,
            top_p=1,
            n_ctx=2048,
            verbose=False
        )
        print("[INFO] Local LLaMA model initialized")

# ------------------------ Routes ------------------------ #

@app.route("/load-doc", methods=["POST"])
def load_doc():
    global vectorstore
    try:
        data = request.get_json(force=True)
        pdf_path = data.get("path")

        if not pdf_path:
            logging.error("Missing 'path' in request.")
            return jsonify({"error": "Missing 'path' in request."}), 400

        if not os.path.exists(pdf_path):
            logging.error(f"File not found: {pdf_path}")
            return jsonify({"error": f"File not found: {pdf_path}"}), 404

        loader = PyPDFLoader(pdf_path)
        docs = loader.load_and_split()

        if not docs:
            logging.error("No content extracted from PDF.")
            return jsonify({"error": "Failed to extract text from PDF."}), 400

        vectorstore = FAISS.from_documents(docs, embedding_model)
        return jsonify({"status": "Document indexed successfully"}), 200

    except Exception as e:
        logging.error(f"/load-doc error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/ask", methods=["POST"])
def ask():
    global vectorstore
    try:
        if vectorstore is None:
            logging.error("Document not loaded.")
            return jsonify({"error": "Document not loaded yet. Call /load-doc first."}), 400

        data = request.get_json(force=True)
        question = data.get("question")

        if not question:
            logging.error("Missing 'question' in request.")
            return jsonify({"error": "Missing 'question' field."}), 400

        retriever = vectorstore.as_retriever(search_kwargs={"k": 2})  # Limit to top 2 chunks
        qa_chain = RetrievalQA.from_chain_type(
            llm=llm_model,
            retriever=retriever
        )

        # Use .invoke instead of deprecated .run
        answer = qa_chain.invoke({"query": question})
        return jsonify({"answer": answer}), 200

    except Exception as e:
        logging.error(f"/ask error: {e}")
        return jsonify({"error": str(e)}), 500

# ------------------------ Main ------------------------ #

if __name__ == "__main__":
    initialize_models()
    print("[INFO] Server running at http://localhost:8000")
    app.run(host="0.0.0.0", port=8000, debug=False)
