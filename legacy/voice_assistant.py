"""
Permaweld Voice Assistant — Advanced Version
Speech-to-Text + AI + Text-to-Speech pipeline
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')
import os
import threading
import time
from datetime import datetime
from dotenv import load_dotenv
load_dotenv()


# ════════════════════════════════════════════════════
# TEXT TO SPEECH — Indian English via edge-tts
# ════════════════════════════════════════════════════
_tts_lock = threading.Lock()

# Indian neural voices from Microsoft Edge TTS (free, no API key)
INDIAN_VOICE_FEMALE = "en-IN-NeerjaNeural"   # natural Indian female
INDIAN_VOICE_MALE   = "en-IN-PrabhatNeural"  # natural Indian male


def tts_indian_bytes(text: str, voice: str = INDIAN_VOICE_FEMALE) -> bytes:
    """Generate MP3 audio bytes with Indian English voice using edge-tts."""
    import asyncio, io, edge_tts

    async def _gen():
        buf = io.BytesIO()
        comm = edge_tts.Communicate(text[:800], voice=voice)
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                buf.write(chunk["data"])
        buf.seek(0)
        return buf.read()

    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        result = loop.run_until_complete(_gen())
        loop.close()
        return result
    except Exception as e:
        print(f"edge-tts error: {e}")
        return b""


def speak(text: str, voice: str = None, rate: int = 165, volume: float = 1.0) -> bool:
    """Speak text — Indian English via edge-tts → system speakers. Falls back to pyttsx3."""
    _voice = voice or INDIAN_VOICE_FEMALE
    with _tts_lock:
        # Try Indian TTS (edge-tts → playsound)
        try:
            audio = tts_indian_bytes(text, voice=_voice)
            if audio:
                import tempfile, os
                with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
                    f.write(audio)
                    tmp = f.name
                try:
                    import playsound
                    playsound.playsound(tmp, block=True)
                except Exception:
                    import subprocess
                    subprocess.run(["start", "/wait", "", tmp], shell=True)
                finally:
                    try: os.unlink(tmp)
                    except: pass
                return True
        except Exception as e:
            print(f"Indian TTS error: {e}")

        # Fallback: pyttsx3 (American accent)
        try:
            import pyttsx3
            engine = pyttsx3.init()
            engine.setProperty('rate', rate)
            engine.setProperty('volume', volume)
            voices = engine.getProperty('voices')
            for v in voices:
                if 'english' in v.name.lower() or 'zira' in v.name.lower() or 'david' in v.name.lower():
                    engine.setProperty('voice', v.id)
                    break
            engine.say(text[:500])
            engine.runAndWait()
            engine.stop()
            return True
        except Exception as e:
            print(f"TTS fallback error: {e}")
            return False


def speak_async(text: str, voice: str = None):
    """Speak in background thread so UI doesn't block."""
    t = threading.Thread(target=speak, args=(text,), kwargs={"voice": voice}, daemon=True)
    t.start()


# ════════════════════════════════════════════════════
# SPEECH TO TEXT — Robust multi-attempt recognition
# ════════════════════════════════════════════════════
def speech_to_text(duration: int = 5, retries: int = 2) -> str:
    """
    Record from mic and transcribe using Google Speech API.
    - Auto-calibrates ambient noise
    - Retries up to `retries` times on failure
    - Returns empty string if nothing detected
    """
    try:
        import speech_recognition as sr
    except ImportError:
        print("speech_recognition not installed. Run: pip install SpeechRecognition")
        return ""

    r = sr.Recognizer()
    r.dynamic_energy_threshold = True
    r.energy_threshold         = 150      # start low, dynamic will adjust up
    r.pause_threshold          = 0.6
    r.non_speaking_duration    = 0.4
    r.phrase_threshold         = 0.2

    for attempt in range(1, retries + 2):
        try:
            print(f"\n--- Attempt {attempt} ---")

            # Find best microphone (prefer Realtek / default)
            mic_names = sr.Microphone.list_microphone_names()
            mic_index = None
            for i, name in enumerate(mic_names):
                if any(k in name.lower() for k in ['realtek', 'microphone', 'input']):
                    mic_index = i
                    break

            with sr.Microphone(device_index=mic_index, sample_rate=16000) as source:
                # Calibrate for 1.2 seconds
                print("Calibrating mic for ambient noise...")
                r.adjust_for_ambient_noise(source, duration=1.2)
                print(f"Energy threshold set to: {r.energy_threshold:.0f}")
                print(f"Listening up to {duration}s — SPEAK NOW...")

                try:
                    audio = r.listen(
                        source,
                        timeout=duration,
                        phrase_time_limit=duration + 2
                    )
                except sr.WaitTimeoutError:
                    print("No speech detected in time window.")
                    if attempt <= retries:
                        print("Retrying...")
                        time.sleep(0.5)
                        continue
                    return ""

            # Transcribe with Google
            print("Sending to Google Speech API...")
            try:
                text = r.recognize_google(audio, language="en-IN")
                text = text.strip()
                if text:
                    print(f"Recognized: '{text}'")
                    return text
                else:
                    print("Empty result from Google API.")
            except sr.UnknownValueError:
                print("Google could not understand the audio.")
            except sr.RequestError as e:
                print(f"Google API request error: {e}")

            if attempt <= retries:
                print("Retrying in 1 second...")
                time.sleep(1.0)

        except Exception as e:
            print(f"STT attempt {attempt} error: {e}")
            if attempt <= retries:
                time.sleep(0.5)

    print("All attempts failed. Returning empty.")
    return ""


# ════════════════════════════════════════════════════
# AI QUERY HANDLER
# ════════════════════════════════════════════════════
def handle_voice_query(text: str, context_hint: str = "") -> str:
    """Send question to Claude with Permaweld business context."""
    try:
        import anthropic
        import pandas as pd

        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

        context = "Permaweld Pvt Ltd — 36 years, energy solutions. Business data:\n"

        try:
            from utils.sales_loader import load_register_by_year, get_available_years
            yrs = get_available_years()
            if yrs:
                df = load_register_by_year(yrs[-1])
                if not df.empty:
                    rev = df["gross_total"].sum() if "gross_total" in df.columns else 0
                    clients = df["client_name"].nunique() if "client_name" in df.columns else 0
                    context += f"Revenue {yrs[-1]}: Rs {rev:,.0f} | Clients: {clients}\n"
        except: pass

        try:
            from smart_accounts import load_outstanding
            df_out = load_outstanding()
            if not df_out.empty and "pending_amount" in df_out.columns:
                context += f"Total Outstanding: Rs {df_out['pending_amount'].sum():,.0f}\n"
        except: pass

        try:
            from utils.stock_loader import get_stock_summary
            ss = get_stock_summary()
            cats = ss.get("categories", {})
            context += f"Stock: {ss.get('total_products',0)} products"
            for cat, info in cats.items():
                context += f" | {cat}: {info.get('total_bal',0):.0f} bal"
            context += "\n"
        except: pass

        try:
            from modules_data import get_tender_summary
            ts = get_tender_summary()
            context += f"Tenders: {ts.get('total_tenders',0)} total | Win rate: {ts.get('win_rate',0):.0f}%\n"
        except: pass

        if context_hint:
            context += f"Context: {context_hint}\n"

        response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=250,
            system=(
                "You are Permaweld's voice AI assistant. "
                "Give SHORT, CLEAR answers — max 2-3 sentences. "
                "Use specific numbers. "
                "Speak naturally as if talking to the MD/owner. "
                "Do NOT use bullet points or markdown — plain speech only."
            ),
            messages=[{"role": "user", "content": f"{context}\nQuestion: {text}"}]
        )
        return response.content[0].text.strip()

    except Exception as e:
        return f"Sorry, could not process that. Error: {str(e)[:80]}"


# ════════════════════════════════════════════════════
# FULL VOICE CONVERSATION (Record → AI → Speak)
# ════════════════════════════════════════════════════
def voice_conversation(duration: int = 5) -> dict:
    """
    Complete pipeline:
    1. Record mic
    2. Transcribe with Google STT
    3. Get AI answer from Claude
    4. Speak the answer with TTS
    Returns dict with question, answer, spoken status.
    """
    # Step 1: Record & transcribe
    question = speech_to_text(duration)
    if not question:
        speak("Sorry, I could not hear you clearly. Please try again.")
        return {
            "question": "",
            "answer":   "No speech detected. Please try again.",
            "spoken":   True
        }

    # Step 2: AI answer
    answer = handle_voice_query(question)

    # Step 3: Speak answer
    spoken = speak(answer)

    return {
        "question": question,
        "answer":   answer,
        "spoken":   spoken
    }


# ════════════════════════════════════════════════════
# QUICK VOICE SEARCH (for Global Search bar)
# ════════════════════════════════════════════════════
def voice_search(duration: int = 5) -> str:
    """
    Just record and transcribe — no AI, no TTS.
    Used by the global search bar to fill the search box.
    """
    return speech_to_text(duration)


# ════════════════════════════════════════════════════
# VOICE STATUS CHECK
# ════════════════════════════════════════════════════
def check_voice_ready() -> dict:
    """Check if all voice components are available."""
    status = {}

    try:
        import speech_recognition as sr
        mics = sr.Microphone.list_microphone_names()
        status["stt"]  = True
        status["mics"] = len(mics)
        status["mic_name"] = mics[1] if len(mics) > 1 else mics[0] if mics else "None"
    except Exception as e:
        status["stt"]  = False
        status["error_stt"] = str(e)

    try:
        import pyttsx3
        status["tts"] = True
    except Exception as e:
        status["tts"] = False
        status["error_tts"] = str(e)

    key = os.getenv("ANTHROPIC_API_KEY","")
    status["api_key"] = bool(key and key.startswith("sk-"))

    status["ready"] = status.get("stt") and status.get("tts") and status.get("api_key")
    return status


# ════════════════════════════════════════════════════
# STANDALONE TEST
# ════════════════════════════════════════════════════
if __name__ == "__main__":
    print("=" * 50)
    print("Permaweld Voice Assistant — Test")
    print("=" * 50)

    print("\n[1] Checking components...")
    st = check_voice_ready()
    print(f"  STT (SpeechRecognition): {'✅' if st['stt'] else '❌'}")
    print(f"  Microphones found: {st.get('mics', 0)}")
    print(f"  Default mic: {st.get('mic_name','?')}")
    print(f"  TTS (pyttsx3): {'✅' if st['tts'] else '❌'}")
    print(f"  API Key: {'✅' if st['api_key'] else '❌ Missing'}")

    if not st["ready"]:
        print("\n❌ Not ready. Fix above issues first.")
    else:
        print("\n[2] Testing TTS...")
        speak("Hello! Permaweld voice assistant is ready.")
        print("TTS OK")

        print("\n[3] Testing voice conversation (speak after beep)...")
        print(">>> SPEAK NOW <<<")
        result = voice_conversation(6)
        print(f"\nQuestion : {result['question']}")
        print(f"Answer   : {result['answer']}")
        print(f"Spoken   : {result['spoken']}")
