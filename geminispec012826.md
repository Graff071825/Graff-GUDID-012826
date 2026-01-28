Technical Specification: Agentic AI Document Intelligence System
1. Executive Summary
This technical specification outlines the design and implementation of an advanced Agentic AI System designed for document processing, intelligence extraction, and automated summary generation. The system is built using Streamlit, leveraging the latest Large Language Models (LLMs) including Gemini 2.5 Flash, Gemini 3 Flash Preview, and GPT-4o-mini.

The primary objective is to provide a seamless workflow for regulatory analyst and data stewards to ingest complex PDF documents, apply high-fidelity OCR, reorganize content into actionable markdown, and execute specialized agents for deep analysis. It features a robust agentic framework governed by agents.yaml and SKILL.md, enabling modular and extensible AI workflows. The system is optimized for deployment on Hugging Face Spaces, ensuring accessibility and scalability while maintaining secure API key management through a hybrid environment-and-user-input approach.

2. System Architecture and Design
2.1 Overview
The system follows a modular architecture consisting of a high-interactivity frontend (Streamlit), a document processing pipeline (PDF trimming and OCR), and an orchestration layer (Agentic Framework). This decoupled design allows for independent scaling and replacement of components, such as upgrading the LLM backend or adding new OCR engines without disrupting the user interface.

2.2 Core Components and Responsibility Matrix
Streamlit Interface (Frontend):
Manages the visual state of the application.
Handles user authentication (API keys).
Coordinates file uploads and sidebar settings.
Render markdown previews and editable text areas.
Document Processing Engine (Core):
PDF Processor: Utilizes PyPDF2 or PyMuPDF for page extraction and metadata reading.
OCR Orchestrator: Bridges the gap between local OCR (Tesseract) and cloud-based Vision LLMs.
Re-transformation Layer: Converts raw OCR text into structured Markdown using heuristic-based reorganization and AI-assisted cleanup.
Agent Orchestrator (Intelligence Layer):
Parses agents.yaml using PyYAML.
Merges local agents.yaml with global SKILL.md rules.
Manages the "Conversation Context" for agent execution.
LLM Connectivity Layer (Provider Layer):
Standardizes requests to Vertex AI (Gemini) and OpenAI API.
Implements exponential backoff for rate limiting.
Tracks token usage for cost monitoring.
Persistence Layer (State Management):
Leverages st.session_state for cross-interaction persistence.
Manages temporary file storage in /tmp for PDF processing.
2.3 Deployment Architecture
The system is designed to be hosted on Hugging Face Spaces. This requires:

app.py: The entry point for the Streamlit application, containing the main layout and event loop.
requirements.txt: List of Python dependencies (Streamlit, PyPDF2, langchain-core, google-generativeai, openai, etc.).
packages.txt: System-level dependencies for Hugging Face (e.g., tesseract-ocr, poppler-utils).
secrets: Integration with Hugging Face's secret management for default API keys to ensure no keys are committed to version control.
3. Functional Specifications
3.1 Input and Multi-modal Preview
The system supports a variety of ingestion pipelines:

Direct Paste: A large text-area for quick analysis of clipboard content.
Batch File Upload: supports .txt, .md, and high-resolution .pdf files.
Enhanced PDF Previewer:
Built using streamlit-pdf-viewer or custom base64-encoded iframe injection.
Allows the user to visually confirm page numbers before initiating the "Trim and OCR" process.
Supports zoom and multi-page navigation.
3.2 Selective PDF Processing (Trim & OCR)
To save on API costs and focus on relevant data, users can precisely target content:

Trimming Logic:
Users input page ranges (e.g., "1-5, 10, 15-20").
The system extracts these pages into a new temporary PDF buffer.
OCR Method Selection:
Local Engine (e.g., Tesseract): Best for clear, digital-first PDFs where speed is prioritized over complex layout retention.
Vision LLM (e.g., Gemini 1.5/2.5 Flash): Best for complex tables, handwritten annotations, or low-quality scans. The system sends images of the trimmed pages to the LLM with a specific "OCR-to-Markdown" prompt.
Hybrid Mode: Performs local OCR first and uses an LLM to "fix" the formatting and errors.
3.3 Reorganization and Semantic Highlighting
After extraction, text undergoes a "Markdown Transformation" phase:

Semantic Reorganization: The system uses a specialized LLM prompt to identify headers, lists, and tables, ensuring the output is valid Markdown.
Keyword Highlighting:
The system scans the document for key regulatory terms (e.g., "Class I", "510(k)", "Contraindication").
These are wrapped in <span style="color:coral">keyword</span>.
Users can add their own keywords via the UI.
Dual Representation: The UI provides a side-by-side view (or toggle) between the raw text and the rendered Markdown.
3.4 Automated Batch Intelligence (ToC Pipeline)
A specialized background service provides a directory-wide overview:

Discovery Phase: Recursively searches the current working directory for all .pdf files.
Standardized Trimming: Automatically extracts the first page (usually the cover page or executive summary) of every identified PDF.
Summarization Phase: An LLM generates a 100-word "Blurb" for each document using a fixed prompt defined in agents.yaml.
Master ToC Construction: compiles these blurbs into a hierarchical Markdown document with links to the original files, serving as a unified entry point for the dataset.
4. Agentic Framework
4.1 agents.yaml Configuration and Standardization
The system’s intelligence is driven by a YAML-based configuration that defines the behavior, persona, and capabilities of each agent. A standardized agents.yaml entry is structured as follows:

agents:
  - name: "Regulatory Analyst"
    id: "reg_analyst"
    role: "Regulatory logic and structured reasoning"
    default_model: "gemini-2.5-flash"
    temperature: 0.2
    max_tokens: 12000
    skills: ["citation_style", "executive_brief"]
    system_prompt: |
      You are an expert regulatory affairs specialist. 
      Your goal is to parse complex documents and extract actionable insights.
Standardization Logic: When a user uploads a custom agents.yaml, the system performs a validation and transformation step. If the file lacks mandatory fields (like id or system_prompt), the system applies default values or maps existing fields to the standard schema using a "Schema Alignment Agent." This ensures that the UI can always correctly render the agent selection and modification panels.

4.2 SKILL.md Ecosystem
SKILL.md acts as a library of shared prompts and formatting rules. By separating skills from agent definitions, the system achieves high maintainability. For example, a citation_style skill defines exactly how an agent should reference a source PDF page. When an agent is invoked, the orchestrator injects the relevant sections of SKILL.md into the LLM's system prompt context.

4.3 Runtime Modification and Management
The UI provides a "Management Suite" for agents:

Download/Upload: Users can export their tailored agents.yaml and SKILL.md for backup or sharing.
Dynamic Override: Before running an agent, users can override the model (switching from gpt-4o-mini to gemini-3-flash-preview for complex tasks) and modify the prompts in a real-time editor.
Agent Chaining: Advanced users can define "chains" where the output of one agent becomes the input for the next, facilitating multi-step reasoning.
5. Security and API Key Orchestration
5.1 Hybrid Key Management
Handling API keys securely is paramount for a system intended for Hugging Face Spaces. The system implements a priority-based key resolution strategy:

Frontend Input: A "Global Settings" sidebar allows users to enter their OPENAI_API_KEY or GOOGLE_API_KEY. These are stored in st.session_state and never persisted to disks.
Environment Variables: If no key is provided in the UI, the system attempts to read from Hugging Face's encrypted "Secrets."
Masking Policy: The UI identifies keys sourced from environment variables and displays them as ●●●●●● [System Default], preventing inadvertent exposure.
5.2 Rate Limiting and Error Handling
The connectivity layer includes a robust middleware to handle API failures:

Transient Error Retry: Retries on 500-level errors or 429 (Rate Limit) with jittered exponential backoff.
Context Window Management: Automatically truncates or summarizes input if the doc size exceeds the model's max_tokens.
6. Technical Implementation and Logic Flows
6.1 PDF First-Page Summarization Workflow
The automated ToC generation follows this algorithmic path:

Initialize pdf_inventory: Scan the working directory using pathlib.
Streamed Extraction: Loop through each file, using pypdf to extract the page[0] object without loading the whole file into memory.
OCR Routing: Determine if the extracted page contains text or images. If image-heavy, trigger the Lora-based Vision OCR.
Parallel Processing: Use concurrent.futures.ThreadPoolExecutor to send summarization requests to the LLM backend simultaneously, reducing total wall-clock time for large directories.
State Aggregation: Collect results and render the Master ToC in the main UI area.
6.2 Agent Execution Lifecycle
When a user clicks "Run Agent":

Context Preparation: The system gathers the current document text (from the editor), the agent’s system prompt, and referenced skills from SKILL.md.
LLM Dispatch: The payload is sent to the selected model API.
Post-Processing: The raw response is parsed for any structured data (like JSON blocks) and then rendered as Markdown with "Coral" keywords highlighted.
History Tracking: The interaction is saved to the session history, allowing the user to "Undo" or "Pivot" to a different agent.
7. Performance and UX Optimization
7.1 Streamlit-Specific Optimizations
Fragment Refreshing: Use @st.fragment (available in newer Streamlit versions) to update only the markdown preview area without re-running the entire file upload logic.
Caching (st.cache_resource): Used for expensive operations like loading large OCR models or initializing LLM clients.
Progressive Disclosure: Use st.expander for advanced settings to keep the main interface clean and "WOW" the user with simplicity first.
7.2 Scalability Considerations
For large-scale document processing, the system is designed to offload heavy OCR tasks to separate worker threads, ensuring the UI remains responsive. The "Trim" feature is the primary defense against excessive resource consumption.

9. Detailed Use Case: Regulatory Post-Market Surveillance
To illustrate the system's power, consider a Regulatory Affairs professional tasked with reviewing 50 new PDF-based Adverse Event reports.

9.1 Phase 1: Rapid Ingestion & Triage
The user points the system to the working directory. The "ToC Pipeline" automatically:

Identifies all 50 PDFs.
Trims the first page (Recall Notification).
Generates 50 summaries in under 2 minutes.
Creates a ToC.md document.
9.2 Phase 2: Deep Dive with Vision OCR
The user identifies Report #12 as "Critical" via the ToC. They upload Report #12 to the main Dashboard.

The user uses the PDF Preview to find the "Corrective Action" section on page 14-16.
They select "Page 14-16" and choose LLM-based OCR.
The system renders the complex table from page 15 into a perfect Markdown table.
Keywords like "Death," "Permanent Injury," and "Malfunction" are instantly highlighted in Coral.
9.3 Phase 3: Agentic Analysis
The user selects the "Safety Signal Detector" agent from the sidebar.

The user overrides the default prompt to focus on "Recursive Patterns in Class II Recalls."
The agent analyzes the OCR'd text, cross-references it with the system's SKILL.md (specifically the data_quality and executive_brief skills), and produces a risk-ranked report.
The user edits the final report directly in the Streamlit UI and downloads it as a PDF or Markdown file.
10. System Flow Diagrams
10.1 High-Level Data Flow
Batch
Selective
User Files: PDF/MD/Txt
Streamlit Multi-modal Ingestion
Process Type?
First-Page Trimming & Summary
Custom Trim & OCR
Master ToC.md
Reorganized Markdown Editor
Agent Execution Layer
LLM API: Gemini/GPT
Final Intelligence Output
Download/Export
10.2 Agent Orchestration Sequence
LLM API
agents.yaml
Orchestrator
Streamlit UI
User
LLM API
agents.yaml
Orchestrator
Streamlit UI
User
Select Agent (id: reg_analyst)
Request Agent Config
Read sys_prompt & skills
Config Data
Populate Edit Fields
Click "Run Agent"
Execute (Prompt + Context)
Send Request (Gemini/GPT)
Raw Response
Render Rendered Markdown (Coral Keywords)
11. Conclusion
The Agentic AI Document Intelligence System represents a significant leap in document-centric AI applications. By combining the rapid prototyping capabilities of Streamlit with the deep reasoning of Agentic LLMs and high-fidelity OCR, the system transforms raw data into actionable intelligence with minimal human friction. Its modular design ensures that it remains at the cutting edge of AI capabilities as new models and processing techniques emerge.

End of Technical Specification
