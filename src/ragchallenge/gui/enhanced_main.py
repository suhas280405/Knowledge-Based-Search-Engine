"""
Enhanced RAG GUI with Document Upload Functionality
Provides a comprehensive interface for document management and Q&A.
"""

from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ragchallenge.api.config import settings

from html import escape
import gradio as gr
import requests as http_requests
from contextvars import ContextVar, copy_context
import json
import uuid
from typing import List, Optional
import os
from concurrent.futures import ThreadPoolExecutor

# Configuration
API_URL = settings.api_base_url

# Authentication state is supplied by Gradio for each browser session.
_current_session = ContextVar('anonymous_session', default=None)

def get_session():
    state = _current_session.get()
    if not state:
        raise RuntimeError('Open the app to start an anonymous workspace.')
    return state

class SessionRequests:
    def __getattr__(self, method):
        def send(*args, **kwargs):
            state = get_session()
            kwargs['headers'] = dict(kwargs.get('headers', {}), Authorization='Bearer ' + state['token'])
            return getattr(http_requests, method)(*args, **kwargs)
        return send

requests = SessionRequests()

def browser_callback(function):
    def callback(*args):
        state = args[-1]
        if not state:
            response = http_requests.post(f'{API_URL}/sessions', timeout=15)
            response.raise_for_status()
            state = response.json()
        marker = _current_session.set(state)
        try:
            result = function(*args[:-1])
            return (*result, state) if isinstance(result, tuple) else (result, state)
        finally:
            _current_session.reset(marker)
    return callback

def upload_document(file_path: str, user_id: str = None) -> dict:
    """Upload a document to the RAG system."""
    if not file_path:
        return {"error": "No file selected"}
    
    if not user_id:
        user_id = get_session()["user_id"]
    
    try:
        with open(file_path, 'rb') as f:
            files = {'file': f}
            params = {'user_id': user_id}
            response = requests.post(f"{API_URL}/documents/upload", files=files, params=params, timeout=60)
        
        if response.status_code == 200:
            return response.json()
        else:
            return {"error": f"Upload failed: {response.text}"}
    except Exception as e:
        return {"error": f"Error uploading file: {str(e)}"}

def upload_multiple_documents(files: List[str], user_id: str = None) -> dict:
    """Upload multiple documents to the RAG system."""
    if not files:
        return {"error": "No files selected"}
    
    if not user_id:
        user_id = get_session()["user_id"]
    
    try:
        files_data = []
        for file_path in files:
            if file_path and os.path.exists(file_path):
                files_data.append(('files', open(file_path, 'rb')))
        
        if not files_data:
            return {"error": "No valid files found"}
        
        params = {'user_id': user_id}
        response = requests.post(f"{API_URL}/documents/upload-multiple", files=files_data, params=params, timeout=60)
        
        # Close all opened files
        for _, file_obj in files_data:
            file_obj.close()
        
        if response.status_code == 200:
            return response.json()
        else:
            return {"error": f"Upload failed: {response.text}"}
    except Exception as e:
        return {"error": f"Error uploading files: {str(e)}"}

def list_user_documents(user_id: str = None) -> dict:
    """List documents in user's knowledge base."""
    if not user_id:
        user_id = get_session()["user_id"]
    
    try:
        response = requests.get(f"{API_URL}/documents/list/{user_id}", timeout=60)
        if response.status_code == 200:
            return response.json()
        else:
            return {"error": f"Failed to list documents: {response.text}"}
    except Exception as e:
        return {"error": f"Error listing documents: {str(e)}"}

def delete_document(document_name: str, user_id: str = None) -> dict:
    """Delete a document from user's knowledge base."""
    if not user_id:
        user_id = get_session()["user_id"]
    
    try:
        response = requests.delete(f"{API_URL}/documents/{user_id}/{document_name}", timeout=60)
        if response.status_code == 200:
            return response.json()
        else:
            return {"error": f"Failed to delete document: {response.text}"}
    except Exception as e:
        return {"error": f"Error deleting document: {str(e)}"}

def get_vectorstore_info(user_id: str = None) -> dict:
    """Get information about user's vector store."""
    if not user_id:
        user_id = get_session()["user_id"]
    
    try:
        response = requests.get(f"{API_URL}/documents/vectorstore/info/{user_id}", timeout=60)
        if response.status_code == 200:
            return response.json()
        else:
            return {"error": f"Failed to get vectorstore info: {response.text}"}
    except Exception as e:
        return {"error": f"Error getting vectorstore info: {str(e)}"}

def clear_vectorstore(user_id: str = None) -> dict:
    """Clear all documents from user's vector store."""
    if not user_id:
        user_id = get_session()["user_id"]
    
    try:
        response = requests.post(f"{API_URL}/documents/clear/{user_id}", params={"confirm": True}, timeout=60)
        if response.status_code == 200:
            return response.json()
        else:
            return {"error": f"Failed to clear vectorstore: {response.text}"}
    except Exception as e:
        return {"error": f"Error clearing vectorstore: {str(e)}"}

def ask_question(question: str, knowledge_base_type: str = "personal", user_id: str = None, provider=None) -> tuple:
    """Ask a question using the RAG system."""
    if not question.strip():
        return "Please enter a question.", "", "", ""
    if provider == 'Compare both':
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(copy_context().run, ask_question, question, knowledge_base_type, user_id, name)
                       for name in ('Gemini', 'Groq')]
            results = [future.result() for future in futures]
        panels = ''.join(f'<section style="flex:1;min-width:250px"><h3>{name}</h3>{result[0]}</section>'
                         for name, result in zip(('Gemini', 'Groq'), results))
        evidence = '\n\n'.join(f'{name}\n{result[2]}' for name, result in zip(('Gemini', 'Groq'), results))
        details = '\n'.join(f'{name}: {result[3]}' for name, result in zip(('Gemini', 'Groq'), results))
        return f'<div style="display:flex;flex-wrap:wrap;gap:24px">{panels}</div>', results[0][1], evidence, details
    
    if not user_id:
        user_id = get_session()["user_id"]
    
    try:
        messages = [{"role": "user", "content": question}]
        
        # Prepare request based on knowledge base type
        if knowledge_base_type == "personal":
            params = {"user_id": user_id, "use_combined": False}
        elif knowledge_base_type == "combined":
            params = {"user_id": user_id, "use_combined": True}
        else:  # default
            params = {}
        if provider is not None:
            params['provider'] = {'Gemini': 'google', 'Groq': 'groq'}[provider]
        
        response = requests.post(
            f"{API_URL}/generate-answer",
            json={"messages": messages},
            params=params, timeout=60
        )
        
        if response.status_code == 200:
            result = response.json()
            
            # Extract answer
            answer = ""
            for msg in result.get("messages", []):
                if msg.get("role") == "assistant":
                    answer = msg.get("content", "")
            
            # Format additional info
            questions = "\n".join(result.get("questions", []))
            documents = "\n\n".join(f"[{src['citation_id']}] {src['filename']} (page {src.get('page') or 'n/a'}, {src.get('knowledge_base', 'default')})\n{src['passage']}" for src in result.get("sources", []))
            kb_type = result.get("knowledge_base_type", knowledge_base_type)
            
            # Enhance the answer display
            model_label = escape(result.get('model', ''))
            enhanced_answer = f'<small>{model_label}</small><pre style="white-space:pre-wrap">' + escape(answer) + '</pre>'
            
            return enhanced_answer, questions, documents, f"Knowledge Base: {kb_type} | Query expansion: {result.get('expansion_status', 'disabled')}"
        else:
            error_msg = f"API Error: {response.status_code} - {response.text}"
            return escape(error_msg), "", "", ""
    
    except Exception as e:
        error_msg = f"Error: {str(e)}"
        return escape(error_msg), "", "", ""

def enhance_answer_display(answer):
    """Enhance the answer display with better formatting for skills and structured content."""
    if not answer:
        return answer
    
    # Convert bullet points to HTML list format
    answer = escape(answer)
    lines = answer.split('\n')
    enhanced_lines = []
    in_list = False
    
    for line in lines:
        line = line.strip()
        if line.startswith('*   **') and line.endswith('**'):
            # Category headers like "Programming Languages:", "Web Technologies & Tools:"
            if in_list:
                enhanced_lines.append('</ul>')
                in_list = False
            category = line.replace('*   **', '').replace('**', '')
            enhanced_lines.append(f'<div style="margin-top:16px;"><h3 style="margin-bottom:8px;">🔹 {category}</h3>')
        elif line.startswith('*   '):
            # Skills items
            if not in_list:
                enhanced_lines.append('<ul style="margin-left:20px;margin-bottom:16px;">')
                in_list = True
            skill = line.replace('*   ', '')
            enhanced_lines.append(f'<li style="margin-bottom:4px;color:#f0f6fc;">{skill}</li>')
        elif line.startswith('**') and line.endswith('**'):
            # Bold headers
            header = line.replace('**', '')
            enhanced_lines.append(f'<h3 style="color:#58a6ff;margin-top:16px;margin-bottom:8px;">{header}</h3>')
        elif line:
            # Regular text
            if in_list:
                enhanced_lines.append('</ul>')
                in_list = False
            enhanced_lines.append(f'<p style="margin-bottom:8px;line-height:1.5;">{line}</p>')
    
    if in_list:
        enhanced_lines.append('</ul>')
    
    enhanced_lines.append('</div>')
    
    return '<div style="background:#161b22;border-radius:8px;padding:20px;border:1px solid #30363d;">' + ''.join(enhanced_lines) + '</div>'

# Gradio interface functions
def handle_file_upload(file):
    """Handle single file upload."""
    if file is None:
        return "No file selected", ""
    
    result = upload_document(file.name)
    
    if "error" in result:
        return f"<div style='color:#ff6b6b;padding:12px;background:#2d1b1b;border-radius:6px;border-left:4px solid #ff6b6b;'>❌ {escape(str(result['error']))}</div>", ""
    else:
        success_html = f"""
        <div style='color:#51cf66;padding:16px;background:#1b2d1b;border-radius:8px;border-left:4px solid #51cf66;'>
            <div style='font-weight:bold;margin-bottom:8px;'>✅ {escape(str(result['message']))}</div>
            <div style='margin-bottom:4px;'>📄 <strong>Document:</strong> {escape(result['document_name'])}</div>
            <div style='margin-bottom:4px;'>📊 <strong>Chunks:</strong> {result['chunks_created']}</div>
            <div>👤 <strong>User ID:</strong> {result['user_id']}</div>
        </div>
        """
        
        # Update global user session
        # Owner is assigned by the API session, never changed by an upload.
        
        return success_html, get_document_list_display()

def handle_multiple_file_upload(files):
    """Handle multiple file upload."""
    if not files:
        return "No files selected", ""
    
    file_paths = [f.name for f in files if f is not None]
    result = upload_multiple_documents(file_paths)
    
    if "error" in result:
        return f"<div style='color:#ff6b6b;padding:12px;background:#2d1b1b;border-radius:6px;border-left:4px solid #ff6b6b;'>❌ {escape(str(result['error']))}</div>", ""
    else:
        success_html = f"""
        <div style='color:#51cf66;padding:16px;background:#1b2d1b;border-radius:8px;border-left:4px solid #51cf66;'>
            <div style='font-weight:bold;margin-bottom:8px;'>✅ Processed {result['total_files']} files</div>
            <div style='margin-bottom:4px;'>📈 <strong>Successful:</strong> {result['successful_uploads']}</div>
            <div style='margin-bottom:4px;'>❌ <strong>Failed:</strong> {result['failed_uploads']}</div>
            <div>👤 <strong>User ID:</strong> {result['user_id']}</div>
        </div>
        """
        
        # Update global user session
        # Owner is assigned by the API session, never changed by an upload.
        
        return success_html, get_document_list_display()

def get_document_list_display():
    """Get formatted display of user documents."""
    result = list_user_documents()
    
    if "error" in result:
        return f"❌ {escape(str(result['error']))}"
    
    if not result.get("documents"):
        return "📭 No documents uploaded yet."
    
    display = f"<div style='margin-bottom:16px;font-weight:bold;font-size:1.1em;'>📚 Knowledge Base ({result['total_documents']} documents)</div>"
    display += "<div style='display:flex;flex-wrap:wrap;gap:16px;'>"
    for doc in result["documents"]:
        display += f"""
        <div style='background:#23272f;border-radius:12px;padding:18px 22px;min-width:220px;box-shadow:0 2px 8px #0002;display:flex;flex-direction:column;align-items:flex-start;'>
            <div style='font-size:1.05em;font-weight:600;margin-bottom:8px;'>📄 {escape(doc['name'])}</div><div>Document ID: {doc['document_id']}</div><div>Status: {doc['status']}</div>
            <div style='margin-bottom:4px;'><span style='color:#7ee787;'>Chunks:</span> <b>{doc['chunks']}</b></div>
            <div style='margin-bottom:4px;'><span style='color:#e2b714;'>Type:</span> <b>{doc['document_type']}</b></div>
        </div>
        """
    display += "</div>"
    return display

def handle_document_deletion(document_name):
    """Handle document deletion."""
    if not document_name.strip():
        return "Please enter a document ID", ""
    
    result = delete_document(document_name.strip())
    
    if "error" in result:
        return f"❌ {escape(str(result['error']))}", get_document_list_display()
    else:
        success_msg = f"✅ {escape(str(result['message']))}\\n"
        success_msg += f"🗑️ Deleted {result['deleted_chunks']} chunks"
        return success_msg, get_document_list_display()

def handle_vectorstore_clear(confirmed=False):
    """Handle clearing the vectorstore."""
    if not confirmed:
        return "Confirm deletion using the checkbox first.", get_document_list_display()
    result = clear_vectorstore()
    
    if "error" in result:
        return f"❌ {escape(str(result['error']))}", ""
    else:
        return f"✅ {escape(str(result['message']))}", "📭 No documents uploaded yet."

def get_vectorstore_info_display():
    """Get vectorstore information display."""
    result = get_vectorstore_info()
    
    if "error" in result:
        return f"❌ {escape(str(result['error']))}"
    
    info = f"<b>📊 Vector Store Information</b><br><br>"
    # info += f"👤 User ID: {result['user_id']}<br>"
    info += f"📚 Total Documents: {result['total_documents']}<br>"
    info += f"📊 Total Chunks: {result['total_chunks']}<br>"
    info += f"📋 Status: {result['status']}<br>"
    return info
    return info

# Create Gradio interface
def create_interface():
    with gr.Blocks(title="RAG Knowledge Base Manager", theme=gr.themes.Soft()) as app:
        browser_session = gr.State(value=None)
        gr.Markdown("# 🧠 RAG Knowledge Base Manager")
        gr.Markdown("Upload documents and ask questions using Retrieval-Augmented Generation (RAG)")
        
        with gr.Tab("📤 Document Upload"):
            gr.Markdown("## Upload Documents to Your Knowledge Base")
            
            with gr.Row():
                with gr.Column(scale=1):
                    gr.Markdown("### Single File Upload")
                    file_upload = gr.File(
                        label="Select Document (PDF, DOCX, TXT, MD)",
                        file_types=[".pdf", ".docx", ".txt", ".md"]
                    )
                    upload_btn = gr.Button("📤 Upload Document", variant="primary")
                    upload_result = gr.HTML(label="Upload Result")
                
                with gr.Column(scale=1):
                    gr.Markdown("### Multiple Files Upload")
                    files_upload = gr.File(
                        label="Select Multiple Documents",
                        file_count="multiple",
                        file_types=[".pdf", ".docx", ".txt", ".md"]
                    )
                    multi_upload_btn = gr.Button("📤 Upload Multiple", variant="primary")
                    multi_upload_result = gr.HTML(label="Batch Upload Result")
        
        with gr.Tab("📚 Knowledge Base"):
            gr.Markdown("## Manage Your Knowledge Base")
            
            with gr.Row():
                with gr.Column(scale=2):
                    gr.Markdown("### 📋 Document List")
                    doc_list = gr.Markdown(value="Your workspace is ready. Upload a document to begin.")
                    refresh_btn = gr.Button("🔄 Refresh List")
                
                with gr.Column(scale=1):
                    gr.Markdown("### 🗑️ Delete Document")
                    doc_to_delete = gr.Textbox(
                        label="Document ID to Delete",
                        placeholder="Paste the document ID from the list..."
                    )
                    delete_btn = gr.Button("🗑️ Delete Document", variant="secondary")
                    delete_result = gr.Textbox(label="Delete Result", lines=2)
                    
                    gr.Markdown("### 📊 Vector Store Info")
                    info_btn = gr.Button("📊 Get Info")
                    vectorstore_info = gr.Markdown()
                    
                    gr.Markdown("### 🧹 Clear All")
                    clear_confirm = gr.Checkbox(label="I confirm deletion of all my documents", value=False)
                    clear_btn = gr.Button("🧹 Clear All Documents", variant="stop")
                    clear_result = gr.Textbox(label="Clear Result", lines=2)
        
        with gr.Tab("❓ Ask Questions"):
            gr.Markdown("## Ask Questions About Your Documents")
            
            with gr.Row():
                with gr.Column(scale=2):
                    question_input = gr.Textbox(
                        label="Your Question",
                        placeholder="Ask anything about your uploaded documents...",
                        lines=3
                    )
                    
                    knowledge_base_choice = gr.Radio(
                        choices=["personal", "combined", "default"],
                        label="Knowledge Base",
                        value="personal",
                        info="Personal: Your documents only | Combined: Your + default docs | Default: Built-in docs only"
                    )
                    
                    answer_provider = gr.Radio(choices=['Gemini', 'Groq', 'Compare both'],
                        value='Gemini', label='Answer provider')
                    ask_btn = gr.Button("🤖 Ask Question", variant="primary", size="lg")
                
                with gr.Column(scale=3):
                    answer_output = gr.HTML(
                        label="Answer",
                        value="<div style='padding:20px;text-align:center;'>Ask a question to see the answer here...</div>"
                    )
                    
                    with gr.Accordion("🔍 Query Details", open=False):
                        questions_output = gr.Textbox(label="Generated Queries", lines=3)
                        documents_output = gr.Textbox(label="Source Documents", lines=4)
                        kb_info_output = gr.Textbox(label="Knowledge Base Info", lines=1)
        
        # Event handlers
        upload_btn.click(
            browser_callback(handle_file_upload),
            inputs=[file_upload, browser_session],
            outputs=[upload_result, doc_list, browser_session]
        )
        
        multi_upload_btn.click(
            browser_callback(handle_multiple_file_upload),
            inputs=[files_upload, browser_session],
            outputs=[multi_upload_result, doc_list, browser_session]
        )
        
        refresh_btn.click(
            browser_callback(lambda: get_document_list_display()),
            inputs=[browser_session],
            outputs=[doc_list, browser_session]
        )
        
        delete_btn.click(
            browser_callback(handle_document_deletion),
            inputs=[doc_to_delete, browser_session],
            outputs=[delete_result, doc_list, browser_session]
        )
        
        info_btn.click(
            browser_callback(get_vectorstore_info_display),
            inputs=[browser_session],
            outputs=[vectorstore_info, browser_session]
        )
        
        clear_btn.click(
            browser_callback(handle_vectorstore_clear),
            inputs=[clear_confirm, browser_session],
            outputs=[clear_result, doc_list, browser_session]
        )
        
        ask_btn.click(
            browser_callback(lambda q, kb, provider: ask_question(q, kb, provider=provider)),
            inputs=[question_input, knowledge_base_choice, answer_provider, browser_session],
            outputs=[answer_output, questions_output, documents_output, kb_info_output, browser_session]
        )
        
        # Auto-refresh document list on tab switch
        app.load(
            browser_callback(lambda: get_document_list_display()),
            inputs=[browser_session],
            outputs=[doc_list, browser_session]
        )
    
    return app

if __name__ == "__main__":
    # Display user session info
    print(f"🚀 Starting RAG Knowledge Base Manager")

    print(f"🔗 API URL: {API_URL}")
    
    # Create and launch the interface
    app = create_interface()
    app.launch(
        server_name=settings.gui_host,
        server_port=settings.gui_port,
        share=settings.gui_share,
        show_error=True
    )
