# Nexa AI Studio
A local Python application for general chat, cited document questions, image understanding and workspace file operations. The default multimodal model is Gemma 3 4B through Ollama. There is no API key or per-question API fee. The weights are a separate download subject to the model provider’s terms.

## Faster response update
Use your existing Ollama model and NexaStudioData directory. For a Windows upgrade, stop the previous launcher, extract this version and copy its NexaStudio files over the existing project folder, keeping .venv. Start_Nexa.bat then starts the updated app. No model download is needed if gemma3:4b is already installed.

Chat answers appear as Ollama generates them. Opening the app starts a background warm-up for the selected local model, and generation requests ask Ollama to keep it loaded for 20 minutes. Cold starts still depend on your hardware and available memory. The last two document indexes are cached in memory for follow-up questions. In addition to the original 13 checks, the streaming test requires the first response fragment to reach a client before the model can finish. Exact timings require a real model on your device.

## First launch on Windows
1. Extract this entire ZIP to a writable folder.
2. Install 64-bit Python 3.11 or 3.12 from https://www.python.org/downloads/windows/ (include the py launcher). Install and open Ollama from https://ollama.com/download/windows.
3. Double-click **Setup_Windows.bat**. It creates a local virtual environment, installs requirements and runs **ollama pull gemma3:4b**. The model download is about 3.3 GB; leave additional disk and memory available. Installation and the first pull need internet.
4. Double-click **Start_Nexa.bat**. Open http://127.0.0.1:8765/ if the browser does not open. Keep the terminal and Ollama running. Model settings shows the installed model tags. Choose gemma3:4b for images. A first reply can take longer while the model loads.
5. Before presenting, double-click **Check_Demo.bat**. It runs the application tests and the real-model check. To run the model check separately, from the extracted NexaStudio directory run **.venv\Scripts\python.exe -m tests.live_model**. It checks real answers for arithmetic, a source question and a sample image. Review the output and test dictation and playback on the presentation machine.

## macOS / Linux or manual setup
Install Ollama from https://ollama.com/download and start its application or run ollama serve in a separate terminal if it is not already running. Then run:
```sh
ollama pull gemma3:4b
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python launch.py
```
On Windows activate using .venv\Scripts\activate.bat in Command Prompt. For legacy binary .doc support install LibreOffice (https://www.libreoffice.org/download/download-libreoffice/), or save the file as .docx. All other supported formats work without LibreOffice.

## Use the assistant
- Start a conversation: ask a general question, then a follow-up. Recent chats persist in SQLite. Up to five shortened previous turns are passed to the model. A new chat starts without an attachment or history.
- Ask a document: attach a PDF, Word document, UTF-8 text or Markdown. Ask a question using terms from the source. Expand Sources to inspect excerpts. Ask “Summarize this document” for a sampled overview. For scanned pages, tables, illustrations or charts in PDFs, enter a 1-based **Visual page** number and ask again. Automatic text extraction cannot see an embedded image. Read visual details against the original before citing them.
- Inspect an image: attach a PNG, JPEG or WebP and ask an explicit question. A vision-capable local model receives the resized pixels. For example, “What shape is labelled B?” Use smaller crops to help with small text. One attachment stays active for follow-ups until detached or replaced.
- File workspace: import a file, create a folder or text file, copy or move a file. Use Ask Nexa on an existing supported file instead of importing it twice. Destination accepts an existing folder or a complete new filename. Parent folders must exist. The assistant preserves existing destination files. Moves copy the bytes before removing the source; an abrupt process shutdown during a move can leave a partial or duplicate file.
- Chat file commands: **create folder Reports**, **create file Reports/notes.txt**, **copy file Reports/notes.txt to backup.txt**, **move file backup.txt to Reports**. Review and apply the populated form. Model-generated replies have no automatic file privileges.
- Local task commands: **Add task: prepare slides**, **Show my tasks**, **Complete task 1**. **Summarize:** followed by at least three sentences runs a local extractive summary. **/intent show my tasks** invokes the project's separately trained six-intent Transformer.
- Dictate fills the composer. Correct the transcript before sending. Use Read aloud and Stop audio on responses. Support varies by browser; speech recognition may use a vendor network service. Text chat, document parsing and file operations use loopback. English is the configured voice language.

## Data, limits and troubleshooting
Workspace files are in ~/NexaStudioData/Workspace (Windows: %USERPROFILE%\NexaStudioData\Workspace). Chats and source excerpts are in conversations.sqlite3 next to the workspace; they are stored as ordinary local files. Samples go into Examples on the first run. Use one launch process per data directory. Close the app before backing up the complete NexaStudioData directory. To try a fresh profile run python launch.py --home ./demo-data --port 8766.
- **Ollama offline:** start the service and use Model settings → Check connection. Run ollama list in a terminal. The default API is http://127.0.0.1:11434. If another application uses port 8765, pass --port 8766 to Nexa.
- **Memory or timeout:** close other large programs and test with ollama run gemma3:4b. Choose an installed smaller text model for general chat if needed; image questions require a model that supports images. The request timeout is 240 seconds.
- **Extracts only:** retrieval worked but model inference was unavailable. You are reading source excerpts. An unrelated query may return no matches.
- **Limits:** one attachment per chat at a time, uploads up to 20 MiB, PDF text extraction up to 250 pages, 1,500 text chunks, images up to 30 megapixels. For protected PDFs use an unlocked copy you are authorized to read. Ask about a specific page for visual analysis; visual mode processes only that page.
- **Name already exists:** choose a new destination or use the existing file. This version manages files inside the workspace and has no delete command.
- **Current information:** general answers use the installed model’s knowledge. Supply a current source file for time-sensitive or institution-specific questions.
- **Offline:** general chat and vision work locally once the compatible model is installed and running. Without Ollama you can still organize files, run local commands and retrieve document excerpts.

## Verify and study
```sh
python -m unittest discover -s tests -v
python -m tests.live_model
```
The automated suite exercises a local protocol fixture for model calls. The separate live test must use the actual downloaded model. For optional reproduction of the small Transformer experiment, install NumPy (tested with 2.3.5 on Python 3.12) and run python research/train.py. It updates research/model.json and research/results.json. No retraining of Gemma is claimed.

## Source map
launch.py serves the interface and typed endpoints. nexa/assistant.py selects actions and builds prompts. nexa/model.py implements the Ollama REST client. nexa/reader.py parses documents, ranks chunks and prepares pixels. nexa/files.py implements scoped filesystem operations. nexa/store.py persists sessions, sources and tasks. nexa/intent.py runs the small trained classifier. web/ contains the browser client and speech controls. research/ has training code, datasets and model metrics. tests/ has integration and live-model checks. submission/ contains the editable report, proposal, slides, viva guide and their PDF copies.
