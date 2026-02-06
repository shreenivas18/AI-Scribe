# Azure AI Medical Scribe

A complete AI-powered medical scribe application using **Azure Speech Services** (for transcription) and **Azure OpenAI** (for clinical summarization).

## Prerequisites
- Python 3.8+
- An Azure Account with:
  - **Azure AI Speech** resource.
  - **Azure OpenAI** resource (with a deployment, e.g., `gpt-4` or `gpt-35-turbo`).

## Setup

1.  **Clone/Open the project**
    Ensure you are in the project folder:
    ```bash
    cd d:/Fuckkk
    ```

2.  **Install Dependencies**
    ```bash
    pip install -r requirements.txt
    ```

3.  **Configure Environment Variables**
    *   Rename the file `.env.example` to `.env`.
    *   Open `.env` and fill in your Azure keys:
        ```ini
        AZURE_SPEECH_KEY=your_azure_speech_key
        AZURE_SPEECH_REGION=your_azure_region (e.g., eastus)
        AZURE_OPENAI_KEY=your_azure_openai_key
        AZURE_OPENAI_ENDPOINT=https://your-resource-name.openai.azure.com/
        AZURE_OPENAI_DEPLOYMENT_NAME=your_model_deployment_name
        ```

## Running the Application

1.  **Start the Flask Backend**
    ```bash
    python app.py
    ```

2.  **Access the UI**
    Open your browser and navigate to:
    [http://127.0.0.1:5000](http://127.0.0.1:5000)

## Features & Usage

### 1. Audio File Upload (Batch)
*   Navigate to the **Upload Audio** tab.
*   Select a medical audio file (`.wav`, `.mp3`, `.m4a`).
*   Click **Upload & Transcribe**.
*   Wait for the transcript and structured clinical note to appear.

### 2. Live Recording (Real-time)
*   Navigate to the **Live Recording** tab.
*   Click **Start Recording**.
*   Speak into your microphone. Only Chrome/Edge/Firefox are supported.
*   The transcript will update in chunks.
*   Click **Stop & Summarize** to finish and generate the note.

## Troubleshooting
*   **"No module named..."**: Run `pip install -r requirements.txt` again.
*   **401 Access Denied**: Double-check your API keys and Region in `.env`.
*   **Microphone issues**: Check browser permissions for microphone access (usually requires `https` or `localhost`).
