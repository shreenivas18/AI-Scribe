import os
import time
import json
import uuid
import threading
import flask
from flask import Flask, request, jsonify, render_template
from dotenv import load_dotenv
import azure.cognitiveservices.speech as speechsdk
from openai import AzureOpenAI

# Load environment variables
load_dotenv()

app = Flask(__name__)

# Configuration
SPEECH_KEY = os.getenv('AZURE_SPEECH_KEY')
SPEECH_REGION = os.getenv('AZURE_SPEECH_REGION')
OPENAI_KEY = os.getenv('AZURE_OPENAI_KEY')
OPENAI_ENDPOINT = os.getenv('AZURE_OPENAI_ENDPOINT')
OPENAI_DEPLOYMENT = os.getenv('AZURE_OPENAI_DEPLOYMENT_NAME')

# Global storage for live sessions (In-memory for simplicity)
live_sessions = {}

def get_speech_config():
    if not SPEECH_KEY or not SPEECH_REGION:
        raise ValueError("Azure Speech credentials not found.")
    speech_config = speechsdk.SpeechConfig(subscription=SPEECH_KEY, region=SPEECH_REGION)
    speech_config.speech_recognition_language = "en-in"
    return speech_config

def get_openai_client():
    if not OPENAI_KEY or not OPENAI_ENDPOINT:
        raise ValueError("Azure OpenAI credentials not found.")
    return AzureOpenAI(
        api_key=OPENAI_KEY,
        api_version="2024-05-01-preview",
        azure_endpoint=OPENAI_ENDPOINT
    )

def generate_clinical_note(transcript_text):
    client = get_openai_client()
    
    system_prompt = """You are an expert AI Medical Scribe. 
    Your task is to analyze the provided medical transcript and generate a structured clinical note.
    ONLY use the information present in the transcript. Do NOT hallucinate.
    If the transcript is empty or irrelevant, state that.
    
    Format the output EXACTLY as follows:
    
    Chief Complaint: [Details]
    History: [Details]
    Assessment: [Details]
    Plan: [Details]
    """
    
    response = client.chat.completions.create(
        model=OPENAI_DEPLOYMENT,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Transcript:\n{transcript_text}"}
        ],
        temperature=0.3
    )
    
    return response.choices[0].message.content

@app.route('/')
def index():
    return render_template('index.html')

# --- Part A: File Upload ---
@app.errorhandler(500)
def internal_error(error):
    return jsonify({'error': 'Internal Server Error', 'details': str(error)}), 500

@app.errorhandler(404)
def not_found_error(error):
    return jsonify({'error': 'Endpoint not found'}), 404

# --- Part A: File Upload ---
@app.route('/api/transcribe-file', methods=['POST'])
def transcribe_file():
    save_path = None
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file uploaded'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No selected file'}), 400
            
        # Save temporarily with correct extension - now always .wav due to frontend conversion
        filename = f"temp_{uuid.uuid4()}.wav"
        save_path = os.path.join(os.getcwd(), filename)
        file.save(save_path)
        
        speech_config = get_speech_config()
        # Simple file config is sufficient as we receive WAV from frontend
        audio_config = speechsdk.audio.AudioConfig(filename=save_path)

        speech_recognizer = speechsdk.SpeechRecognizer(speech_config=speech_config, audio_config=audio_config)
        
        # Continuous recognition
        done_event = threading.Event()
        all_results = []
        cancellation_reason = []
        
        def handle_final_result(evt):
            all_results.append(evt.result.text)
            
        def stop_cb(evt):
            speech_recognizer.stop_continuous_recognition()
            done_event.set()
            
        def canceled_cb(evt):
            cancellation_details = evt.result.cancellation_details
            error_msg = f"Reason: {cancellation_details.reason}"
            if cancellation_details.reason == speechsdk.CancellationReason.Error:
                error_msg += f", ErrorDetails: {cancellation_details.error_details}"
            print(f"DEBUG: Canceled: {error_msg}")
            cancellation_reason.append(error_msg)
            speech_recognizer.stop_continuous_recognition()
            done_event.set()

        speech_recognizer.recognized.connect(handle_final_result)
        speech_recognizer.session_stopped.connect(stop_cb)
        speech_recognizer.canceled.connect(canceled_cb)

        speech_recognizer.start_continuous_recognition()
        done_event.wait()
        
        full_transcript = " ".join(all_results)
        
        if not full_transcript.strip():
             error_details = "; ".join(cancellation_reason) if cancellation_reason else "No speech recognized. Audio might be silent or format unsupported."
             return jsonify({'error': f"Transcription failed. {error_details}"}), 400

        # Generate Note
        note = generate_clinical_note(full_transcript)
        
        return jsonify({
            'transcript': full_transcript,
            'clinical_note': note
        })
        
    except Exception as e:
        print(f"Error in transcribe_file: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        if save_path and os.path.exists(save_path):
            try:
                os.remove(save_path)
            except Exception as e:
                print(f"Warning: Could not remove temp file {save_path}: {e}")

# --- Part B: Live Transcription (Chunk Application) ---

@app.route('/api/start-live', methods=['POST'])
def start_live():
    session_id = str(uuid.uuid4())
    live_sessions[session_id] = []
    # In a more complex setup, we could initialize a PushStream here
    return jsonify({'session_id': session_id, 'status': 'started'})

@app.route('/api/process-audio-chunk', methods=['POST'])
def process_audio_chunk():
    # Frontend sends small blobs (e.g. 3-5 seconds)
    # We transcribe them individually and append to session
    # Note: Context might be lost between chunks with this simple method, 
    # but it avoids complex stream management for this demo.
    
    # IMPROVED METHOD: We truly want 'continuous' feel. 
    # But for an HTTP API, stateless chunks are easiest.
    
    session_id = request.form.get('session_id')
    if not session_id or session_id not in live_sessions:
        return jsonify({'error': 'Invalid session'}), 400
        
    if 'audio_data' not in request.files:
        return jsonify({'error': 'No audio data'}), 400
        
    file = request.files['audio_data']
    # Browser MediaRecorder sends WebM (usually), so we must save as .webm for SDK to have a chance,
    # or rely on Azure's GStreamer/codec support.
    temp_chunk = f"chunk_{uuid.uuid4()}.webm"
    file.save(temp_chunk)
    
    try:
        speech_config = get_speech_config()
        # Explicitly tell Azure it's a file. It uses extensions to hint codecs.
        audio_config = speechsdk.audio.AudioConfig(filename=temp_chunk)
        speech_recognizer = speechsdk.SpeechRecognizer(speech_config=speech_config, audio_config=audio_config)
        
        result = speech_recognizer.recognize_once()
        
        text = ""
        print(f"DEBUG: Chunk processed. Reason: {result.reason}")
        
        if result.reason == speechsdk.ResultReason.RecognizedSpeech:
            text = result.text
            live_sessions[session_id].append(text)
        elif result.reason == speechsdk.ResultReason.NoMatch:
            print("DEBUG: No speech could be recognized")
        elif result.reason == speechsdk.ResultReason.Canceled:
            cancellation_details = result.cancellation_details
            print("DEBUG: Speech Recognition canceled: {}".format(cancellation_details.reason))
            print("DEBUG: Error details: {}".format(cancellation_details.error_details))

        return jsonify({'transcript_chunk': text})
        
    except Exception as e:
        print(f"Error processing chunk: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        if os.path.exists(temp_chunk):
            try:
                os.remove(temp_chunk)
            except:
                pass

@app.route('/api/stop-live', methods=['POST'])
def stop_live():
    data = request.json
    session_id = data.get('session_id')
    
    if not session_id or session_id not in live_sessions:
        return jsonify({'error': 'Invalid session'}), 400
        
    full_transcript = " ".join(live_sessions[session_id])
    
    # Generate Note
    try:
        note = generate_clinical_note(full_transcript)
        del live_sessions[session_id] # Cleanup
        return jsonify({
            'transcript': full_transcript,
            'clinical_note': note
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)
