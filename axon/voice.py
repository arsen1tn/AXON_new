"""Local voice input: Vosk waits for the wake word, Whisper transcribes the command."""
import json, logging, re, threading, time
from collections import deque
from . import config, tools

RATE, BLOCK = 16000, 4000  # quarter-second blocks
state = {"on": False, "status": "", "wake": 0, "texts": [], "mute": 0}
stop = threading.Event()
thread = None

def normalize(text):
    """Turn speech into the chat command format."""
    text = tools.strip_name(text.strip()).rstrip(" .!")
    return re.sub(r"^(открой|найди|задача|экран|поиск|код|блендер)\b[\s,:.]*(?=\S)", r"\1: ", text, flags=re.I)

def loop():
    try:
        import numpy as np, sounddevice as sd
        from vosk import Model, KaldiRecognizer, SetLogLevel
        from faster_whisper import WhisperModel
        SetLogLevel(-1)
        state["status"] = "загружаю модели (первый раз скачиваются)"
        vosk = Model(model_name="vosk-model-small-ru-0.22")
        whisper = WhisperModel(config.get("WHISPER_MODEL", "small"), device="cpu", compute_type="int8")
        wake = lambda: KaldiRecognizer(vosk, RATE, '["аксон", "эй аксон", "[unk]"]')
        recent = deque(maxlen=4)
        need_wake = config.get("VOICE_WAKE") == "1"
        if not need_wake:
            wake = lambda: KaldiRecognizer(vosk, RATE)  # any speech starts a phrase
        with sd.RawInputStream(samplerate=RATE, blocksize=BLOCK, dtype="int16", channels=1) as mic:
            waiter = wake()
            while not stop.is_set():
                state["status"] = "жду «Аксон»" if need_wake else "слушаю, говорите"
                block = bytes(mic.read(BLOCK)[0])
                if time.time() < state["mute"]:  # our own speech: ignore it
                    waiter = wake()
                    recent.clear()
                    continue
                recent.append(block)
                if waiter.AcceptWaveform(block):
                    said = json.loads(waiter.Result()).get("text", "")
                else:
                    said = json.loads(waiter.PartialResult()).get("partial", "")
                if not ("аксон" in said if need_wake else said):
                    continue
                state["wake"] += 1
                state["status"] = "слушаю"
                audio, ear, start = list(recent), KaldiRecognizer(vosk, RATE), time.time()
                for b in audio:
                    ear.AcceptWaveform(b)
                last, heard, before = time.time(), not need_wake, ""
                pause = float(config.get("VOICE_PAUSE", "2.5"))
                while not stop.is_set() and time.time() - start < 45:
                    audio.append(bytes(mic.read(BLOCK)[0]))
                    if ear.AcceptWaveform(audio[-1]):
                        said = json.loads(ear.Result()).get("text", "")
                    else:
                        said = json.loads(ear.PartialResult()).get("partial", "")
                    if said != before and normalize(said):
                        last, heard = time.time(), True
                    before = said
                    if time.time() - last > (pause if heard else 6):
                        break
                state["status"] = "распознаю"
                samples = np.frombuffer(b"".join(audio), np.int16).astype(np.float32) / 32768
                parts, _ = whisper.transcribe(samples, language=config.get("AXON_LANG", "ru"), vad_filter=True,
                                              initial_prompt="Аксон, открой калькулятор. Запусти Chrome." if need_wake else None)
                text = normalize(" ".join(p.text.strip() for p in parts))
                noise = re.search("продолжение следует|субтитр|спасибо за просмотр", text, re.I)
                if len(text) > 2 and not noise:
                    state["texts"].append(text)
                mic.read(mic.read_available)  # drop what piled up meanwhile
                waiter = wake()
                recent.clear()
        state["status"] = ""
    except Exception as e:
        logging.getLogger("axon").warning("voice: %s %s", type(e).__name__, e)
        state["status"] = f"голос не запустился: {type(e).__name__}: {e}"[:200]
    state["on"] = False

def switch(on):
    global thread
    if not on:
        stop.set()
        state["on"] = False
    elif not (thread and thread.is_alive()):
        stop.clear()
        state.update(on=True, texts=[])
        thread = threading.Thread(target=loop, daemon=True)
        thread.start()

def poll(speaking=False):
    if speaking:
        state["mute"] = time.time() + 1.5
    texts, state["texts"] = state["texts"], []
    return {**state, "texts": texts}
