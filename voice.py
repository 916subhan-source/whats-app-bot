import os
import json
import base64
import asyncio
import httpx
from typing import Optional, Tuple
from dotenv import load_dotenv

load_dotenv()

ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "")
SPEECHMATICS_API_KEY = os.getenv("SPEECHMATICS_API_KEY", "")
DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY", "")
ASSEMBLYAI_API_KEY = os.getenv("ASSEMBLYAI_API_KEY", "")
HF_API_KEY = os.getenv("HF_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
WHATSAPP_ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN")
EVOLUTION_API_URL = os.getenv("EVOLUTION_API_URL")
EVOLUTION_API_KEY = os.getenv("EVOLUTION_API_KEY")
EVOLUTION_INSTANCE_NAME = os.getenv("EVOLUTION_INSTANCE_NAME", "cherri perri")

async def download_whatsapp_media(media_id: str, access_token: str = None) -> Tuple[Optional[bytes], Optional[str]]:
    """Downloads audio stream from Meta WhatsApp Cloud API."""
    token = access_token or os.getenv("WHATSAPP_ACCESS_TOKEN")
    if not token or not media_id:
        return None, None
    headers = {"Authorization": f"Bearer {token}"}
    try:
        url = f"https://graph.facebook.com/v21.0/{media_id}"
        async with httpx.AsyncClient(timeout=15.0) as client:
            meta_res = await client.get(url, headers=headers)
            if meta_res.status_code != 200:
                print(f"[VOICE DOWNLOAD ERROR] Meta media query failed ({meta_res.status_code}): {meta_res.text}")
                return None, None
            media_info = meta_res.json()
            download_url = media_info.get("url")
            mime_type = media_info.get("mime_type", "audio/ogg")
            if not download_url:
                return None, None

            # Download actual audio bytes
            audio_res = await client.get(download_url, headers=headers)
            if audio_res.status_code == 200:
                print(f"[VOICE DOWNLOAD OK] Downloaded {len(audio_res.content)} bytes of audio ({mime_type})")
                return audio_res.content, mime_type
            else:
                print(f"[VOICE DOWNLOAD ERROR] Failed to fetch audio stream ({audio_res.status_code})")
                return None, None
    except Exception as e:
        print(f"[VOICE EXCEPTION] Error downloading media: {e}")
        return None, None

async def download_evolution_media(evo_data: dict) -> Optional[bytes]:
    """Downloads voice note / audio bytes from Evolution API."""
    url = (EVOLUTION_API_URL or os.getenv("EVOLUTION_API_URL", "")).rstrip("/")
    key = EVOLUTION_API_KEY or os.getenv("EVOLUTION_API_KEY", "")
    inst = EVOLUTION_INSTANCE_NAME or os.getenv("EVOLUTION_INSTANCE_NAME", "cherri perri")
    if not (url and key and inst):
        return None
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            evo_url = f"{url}/chat/getBase64FromMediaMessage/{inst}"
            res = await client.post(
                evo_url,
                headers={"apikey": key},
                json={"message": evo_data, "convertToMp4": False}
            )
            if res.status_code in (200, 201):
                data = res.json()
                b64 = data.get("base64")
                if b64:
                    if "," in b64:
                        b64 = b64.split(",", 1)[1]
                    raw_bytes = base64.b64decode(b64)
                    print(f"[EVO AUDIO DOWNLOAD OK] Retrieved {len(raw_bytes)} bytes of voice audio")
                    return raw_bytes
            else:
                print(f"[EVO MEDIA DOWNLOAD WARN] Status {res.status_code}: {res.text[:100]}")
    except Exception as e:
        print(f"[EVO MEDIA DOWNLOAD ERROR] {e}")
    return None

async def transcribe_with_elevenlabs(audio_bytes: bytes, mime_type: str, api_key: str) -> Optional[str]:
    """Transcribes audio using ElevenLabs Scribe STT model (ultra-accurate multilingual)."""
    try:
        url = "https://api.elevenlabs.io/v1/speech-to-text"
        headers = {"xi-api-key": api_key}
        ext = "ogg" if "ogg" in mime_type else ("mp3" if "mp3" in mime_type else "m4a")
        files = {
            "file": (f"audio.{ext}", audio_bytes, mime_type.split(";")[0])
        }
        data = {
            "model_id": "scribe_v1"
        }
        async with httpx.AsyncClient(timeout=25.0) as client:
            res = await client.post(url, headers=headers, files=files, data=data)
            if res.status_code == 200:
                result = res.json()
                text = result.get("text", "").strip()
                lang = result.get("language_code", "")
                print(f"[ELEVENLABS SCRIBE OK] Transcribed ({lang}): \"{text}\"")
                return text
            else:
                print(f"[ELEVENLABS SCRIBE ERROR] Status {res.status_code}: {res.text}")
    except Exception as e:
        print(f"[ELEVENLABS SCRIBE EXCEPTION] {e}")
    return None

async def transcribe_with_speechmatics(audio_bytes: bytes, mime_type: str, api_key: str) -> Optional[str]:
    """Transcribes audio using Speechmatics ASR API (Urdu & English support)."""
    try:
        url = "https://asr.api.speechmatics.com/v2/jobs/"
        headers = {"Authorization": f"Bearer {api_key}"}
        ext = "ogg" if "ogg" in mime_type else ("mp3" if "mp3" in mime_type else "wav")
        clean_mime = mime_type.split(";")[0].strip() or "audio/ogg"
        config = {
            "type": "transcription",
            "transcription_config": {
                "language": "auto",
                "operating_point": "enhanced"
            }
        }
        files = {
            "data_file": (f"audio.{ext}", audio_bytes, clean_mime),
            "config": (None, json.dumps(config), "application/json")
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            res = await client.post(url, headers=headers, files=files)
            if res.status_code != 201:
                print(f"[SPEECHMATICS SUBMIT ERROR] Status {res.status_code}: {res.text[:200]}")
                return None
            job_id = res.json().get("id")
            if not job_id:
                return None

            poll_url = f"https://asr.api.speechmatics.com/v2/jobs/{job_id}"
            for _ in range(25):
                await asyncio.sleep(0.8)
                poll_res = await client.get(poll_url, headers=headers)
                if poll_res.status_code == 200:
                    status = poll_res.json().get("job", {}).get("status")
                    if status == "done":
                        tx_res = await client.get(f"{poll_url}/transcript?format=txt", headers=headers)
                        if tx_res.status_code == 200:
                            text = tx_res.text.strip()
                            if text:
                                print(f"[SPEECHMATICS OK] Transcribed: \"{text}\"")
                                return text
                        return None
                    elif status == "rejected":
                        print(f"[SPEECHMATICS WARN] Job rejected: {poll_res.text[:200]}")
                        return None
    except Exception as e:
        print(f"[SPEECHMATICS EXCEPTION] {e}")
    return None

async def transcribe_with_deepgram(audio_bytes: bytes, mime_type: str, api_key: str) -> Optional[str]:
    """Transcribes audio using Deepgram Nova-2 STT API."""
    try:
        url = "https://api.deepgram.com/v1/listen?model=nova-2&smart_format=true&detect_language=true"
        clean_mime = mime_type.split(";")[0].strip() or "audio/ogg"
        headers = {
            "Authorization": f"Token {api_key}",
            "Content-Type": clean_mime
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.post(url, headers=headers, content=audio_bytes)
            if res.status_code == 200:
                data = res.json()
                channels = data.get("results", {}).get("channels", [])
                if channels:
                    alts = channels[0].get("alternatives", [])
                    if alts:
                        text = alts[0].get("transcript", "").strip()
                        if text:
                            print(f"[DEEPGRAM OK] Transcribed: \"{text}\"")
                            return text
            else:
                print(f"[DEEPGRAM ERROR] Status {res.status_code}: {res.text[:200]}")
    except Exception as e:
        print(f"[DEEPGRAM EXCEPTION] {e}")
    return None

async def transcribe_with_assemblyai(audio_bytes: bytes, mime_type: str, api_key: str) -> Optional[str]:
    """Transcribes audio using AssemblyAI Universal STT API."""
    try:
        headers = {"authorization": api_key}
        async with httpx.AsyncClient(timeout=20.0) as client:
            up_res = await client.post("https://api.assemblyai.com/v2/upload", headers=headers, content=audio_bytes)
            if up_res.status_code != 200:
                print(f"[ASSEMBLYAI UPLOAD ERROR] Status {up_res.status_code}: {up_res.text[:200]}")
                return None
            upload_url = up_res.json().get("upload_url")
            if not upload_url:
                return None

            tx_res = await client.post(
                "https://api.assemblyai.com/v2/transcript",
                headers=headers,
                json={"audio_url": upload_url, "language_detection": True}
            )
            if tx_res.status_code != 200:
                print(f"[ASSEMBLYAI SUBMIT ERROR] Status {tx_res.status_code}: {tx_res.text[:200]}")
                return None
            tx_id = tx_res.json().get("id")
            if not tx_id:
                return None

            poll_url = f"https://api.assemblyai.com/v2/transcript/{tx_id}"
            for _ in range(25):
                await asyncio.sleep(0.7)
                poll_res = await client.get(poll_url, headers=headers)
                if poll_res.status_code == 200:
                    data = poll_res.json()
                    status = data.get("status")
                    if status == "completed":
                        text = (data.get("text") or "").strip()
                        if text:
                            print(f"[ASSEMBLYAI OK] Transcribed: \"{text}\"")
                            return text
                        return None
                    elif status == "error":
                        print(f"[ASSEMBLYAI ERROR] {data.get('error')}")
                        return None
    except Exception as e:
        print(f"[ASSEMBLYAI EXCEPTION] {e}")
    return None

async def transcribe_with_huggingface(audio_bytes: bytes, mime_type: str, api_key: str) -> Optional[str]:
    """Transcribes audio using Hugging Face Inference Router (Whisper Large v3 Turbo)."""
    try:
        url = "https://router.huggingface.co/hf-inference/models/openai/whisper-large-v3-turbo"
        clean_mime = mime_type.split(";")[0].strip() or "audio/ogg"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": clean_mime
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            res = await client.post(url, headers=headers, content=audio_bytes)
            if res.status_code == 200:
                data = res.json()
                text = (data.get("text") or "").strip() if isinstance(data, dict) else ""
                if text:
                    print(f"[HF WHISPER OK] Transcribed: \"{text}\"")
                    return text
            else:
                print(f"[HF WHISPER ERROR] Status {res.status_code}: {res.text[:200]}")
    except Exception as e:
        print(f"[HF WHISPER EXCEPTION] {e}")
    return None

async def transcribe_with_groq(audio_bytes: bytes, mime_type: str, api_key: str) -> Optional[str]:
    try:
        url = "https://api.groq.com/openai/v1/audio/transcriptions"
        headers = {"Authorization": f"Bearer {api_key}"}
        ext = "ogg" if "ogg" in mime_type else ("mp3" if "mp3" in mime_type else "m4a")
        files = {
            "file": (f"audio.{ext}", audio_bytes, mime_type.split(";")[0])
        }
        data = {
            "model": "whisper-large-v3-turbo",
            "language": "ur",
            "prompt": "Cherry Peri Fast Food D.I. Khan, Muryali Mod, Chashma Road, Topanwala Chowk, Cantt, Circular Road, Bannu Road, Multan Road, customer food order, deal, burger, pizza, delivery address, takeaway, Subhan, Roman Urdu, Urdu",
            "response_format": "text"
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.post(url, headers=headers, files=files, data=data)
            if res.status_code == 200:
                text = res.text.strip()
                print(f"[GROQ WHISPER OK] Transcribed: \"{text}\"")
                return text
            else:
                print(f"[GROQ ERROR] Status {res.status_code}: {res.text}")
    except Exception as e:
        print(f"[GROQ EXCEPTION] {e}")
    return None

async def transcribe_with_gemini(audio_bytes: bytes, mime_type: str, api_key: str) -> Optional[str]:
    clean_mime = mime_type.split(";")[0].strip() or "audio/ogg"
    b64_audio = base64.b64encode(audio_bytes).decode("utf-8")
    models = ["gemini-2.0-flash", "gemini-1.5-flash", "gemini-flash-latest"]

    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        payload = {
            "contents": [
                {
                    "parts": [
                        {
                            "inline_data": {
                                "mime_type": clean_mime,
                                "data": b64_audio
                            }
                        },
                        {
                            "text": (
                                "You are a speech-to-text transcriber for a Pakistani food restaurant (Cherry Peri Fast Food in D.I. Khan). "
                                "Transcribe the customer's audio recording word-for-word into Roman Urdu or English. "
                                "Common words: burger, zinger, pizza, deal, student viral deal, broast, fries, drink, address, tank adda, circular road, shop. "
                                "Output ONLY the transcribed words. Do not add any greeting, commentary, or explanation."
                            )
                        }
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.2,
                "maxOutputTokens": 200
            }
        }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                res = await client.post(url, json=payload)
                if res.status_code == 200:
                    data = res.json()
                    candidates = data.get("candidates", [])
                    if candidates:
                        parts = candidates[0].get("content", {}).get("parts", [])
                        for p in parts:
                            if "text" in p and not p.get("thought", False):
                                text = p["text"].strip()
                                if text:
                                    print(f"[GEMINI AUDIO OK] Transcribed ({model}): \"{text}\"")
                                    return text
        except Exception as e:
            print(f"[GEMINI AUDIO ERROR] {model}: {e}")
    return None

async def transcribe_with_aws(audio_bytes: bytes, mime_type: str) -> Optional[str]:
    """Transcribes audio using Amazon Transcribe on your AWS project."""
    try:
        import boto3
        import uuid
        
        aws_key = os.getenv("AWS_ACCESS_KEY_ID")
        aws_secret = os.getenv("AWS_SECRET_ACCESS_KEY")
        aws_region = os.getenv("AWS_DEFAULT_REGION", "ap-southeast-2")
        bucket_name = os.getenv("AWS_S3_VOICE_BUCKET", "cherry-peri-voice-733437129593")
        
        if not (aws_key and aws_secret):
            return None
            
        session = boto3.Session(
            aws_access_key_id=aws_key,
            aws_secret_access_key=aws_secret,
            region_name=aws_region
        )
        s3 = session.client('s3')
        transcribe = session.client('transcribe')
        
        ext = "ogg" if "ogg" in mime_type else ("mp3" if "mp3" in mime_type else "wav")
        file_key = f"voice_notes/{uuid.uuid4().hex}.{ext}"
        
        # 1. Upload audio bytes to S3 bucket
        s3.put_object(Bucket=bucket_name, Key=file_key, Body=audio_bytes)
        s3_uri = f"s3://{bucket_name}/{file_key}"
        
        # 2. Start Transcribe Job
        job_name = f"cp_job_{uuid.uuid4().hex[:12]}"
        transcribe.start_transcription_job(
            TranscriptionJobName=job_name,
            Media={'MediaFileUri': s3_uri},
            MediaFormat=ext,
            IdentifyLanguage=True,
            LanguageOptions=['ur-PK', 'ur-IN', 'en-US', 'en-GB']
        )
        
        # 3. Poll for completion
        for _ in range(30):
            await asyncio.sleep(1.0)
            res = transcribe.get_transcription_job(TranscriptionJobName=job_name)
            job = res.get('TranscriptionJob', {})
            status = job.get('TranscriptionJobStatus')
            if status == 'COMPLETED':
                transcript_url = job.get('Transcript', {}).get('TranscriptFileUri')
                if transcript_url:
                    async with httpx.AsyncClient(timeout=10.0) as client:
                        tr_res = await client.get(transcript_url)
                        if tr_res.status_code == 200:
                            tr_json = tr_res.json()
                            transcripts = tr_json.get('results', {}).get('transcripts', [])
                            if transcripts:
                                text = transcripts[0].get('transcript', '').strip()
                                print(f"[AWS TRANSCRIBE OK] Transcribed: \"{text}\"")
                                try:
                                    s3.delete_object(Bucket=bucket_name, Key=file_key)
                                except Exception:
                                    pass
                                return text
                return None
            elif status == 'FAILED':
                print(f"[AWS TRANSCRIBE FAILED] {job.get('FailureReason')}")
                return None
    except Exception as e:
        print(f"[AWS TRANSCRIBE EXCEPTION] {e}")
    return None

async def transcribe_audio_bytes(audio_bytes: bytes, mime_type: str = "audio/ogg") -> Optional[str]:
    """Transcribes raw audio bytes using the best available configured speech-to-text provider."""
    use_mime = mime_type or "audio/ogg"

    # 1. Groq Whisper Large-v3-Turbo (Top priority - fastest ~0.3s and 100% accurate for D.I. Khan local areas & Urdu)
    groq_key = os.getenv("GROQ_API_KEY") or GROQ_API_KEY
    if groq_key:
        text = await transcribe_with_groq(audio_bytes, use_mime, groq_key)
        if text:
            return text

    # 2. ElevenLabs Scribe (Backup #1 - high accuracy for multilingual speech)
    elevenlabs_key = os.getenv("ELEVENLABS_API_KEY") or ELEVENLABS_API_KEY
    if elevenlabs_key:
        text = await transcribe_with_elevenlabs(audio_bytes, use_mime, elevenlabs_key)
        if text:
            return text

    # 3. Speechmatics Enhanced (Backup #2 - high accuracy multilingual & Urdu)
    speechmatics_key = os.getenv("SPEECHMATICS_API_KEY") or SPEECHMATICS_API_KEY
    if speechmatics_key:
        text = await transcribe_with_speechmatics(audio_bytes, use_mime, speechmatics_key)
        if text:
            return text

    # 4. Deepgram Nova-2 (Backup #3)
    deepgram_key = os.getenv("DEEPGRAM_API_KEY") or DEEPGRAM_API_KEY
    if deepgram_key:
        text = await transcribe_with_deepgram(audio_bytes, use_mime, deepgram_key)
        if text:
            return text

    # 5. AssemblyAI Universal (Backup #4)
    assemblyai_key = os.getenv("ASSEMBLYAI_API_KEY") or ASSEMBLYAI_API_KEY
    if assemblyai_key:
        text = await transcribe_with_assemblyai(audio_bytes, use_mime, assemblyai_key)
        if text:
            return text

    # 6. Hugging Face Whisper (Backup #5)
    hf_key = os.getenv("HF_API_KEY") or HF_API_KEY
    if hf_key:
        text = await transcribe_with_huggingface(audio_bytes, use_mime, hf_key)
        if text:
            return text

    # 7. Gemini Multimodal Audio (Backup #6)
    gemini_key = os.getenv("GEMINI_API_KEY")
    if gemini_key:
        text = await transcribe_with_gemini(audio_bytes, use_mime, gemini_key)
        if text:
            return text

    # 8. Amazon Transcribe (AWS Project Cloud Transcription - Final Backup)
    if os.getenv("AWS_ACCESS_KEY_ID") and os.getenv("AWS_SECRET_ACCESS_KEY"):
        text = await transcribe_with_aws(audio_bytes, use_mime)
        if text:
            return text

    print("[VOICE] No speech-to-text service succeeded.")
    return None

async def transcribe_whatsapp_voice(media_id: str, mime_type: str = "audio/ogg") -> Optional[str]:
    """Downloads audio from Meta Cloud API by media_id and transcribes it."""
    audio_bytes, actual_mime = await download_whatsapp_media(media_id)
    if not audio_bytes:
        print("[VOICE] Could not download audio from WhatsApp.")
        return None
    return await transcribe_audio_bytes(audio_bytes, actual_mime or mime_type)
