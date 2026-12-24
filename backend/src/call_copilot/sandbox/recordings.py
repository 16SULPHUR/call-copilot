"""The voices of the sample calls: who sounds like what, and the sound of each sentence.

Gemini spoke every call once, with `python -m call_copilot record`. The results are saved in the
folder recordings/, one file per line, so playing a call costs nothing, needs no key and always
sounds the same.
"""

import asyncio
import hashlib
import logging
import math
import wave
from array import array
from itertools import pairwise
from pathlib import Path
from typing import NamedTuple

from google import genai
from google.genai import types

from call_copilot.calls.tables import Speaker
from call_copilot.sandbox.sample_calls import SAMPLE_CALLS, ScriptLine

log = logging.getLogger(__name__)

FOLDER = Path(__file__).parent / "recordings"
# Samples per second, 2 bytes each. A phone line uses 8,000 as well, which is why voices on the
# phone sound a little dull. It makes our calls sound real, and the files three times smaller.
RATE = 8000
GEMINI_RATE = 24_000
# Each model has its own free limit, a few requests a day. When one refuses, the next one tries.
MODELS = ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"]
REST = 21  # seconds between two calls, because a free account may ask 3 times a minute
TRIES = 4
SHORTEST_PAUSE = 0.15  # seconds. Shorter silences are part of a word
SLOWEST, FASTEST = 6, 32  # letters per second
QUIET = 300  # out of 32,767. Anything softer counts as silence


class Actor(NamedTuple):
    voice: str  # one of Gemini's ready-made voices
    manner: str


SUPPORT = Actor(
    "Charon", "warm and helpful Indian call centre agent, natural Hinglish, on the phone"
)
# The key is the caller's number, as in SAMPLE_CALLS. The same person keeps the same voice.
CUSTOMERS: dict[str | None, Actor] = {
    "+919000000001": Actor("Kore", "polite but tired of waiting, natural Hinglish, on the phone"),
    "+919000000002": Actor("Puck", "impatient and annoyed, fast casual Hinglish, on the phone"),
    "+919000000003": Actor("Leda", "cheerful, thinking aloud, natural Hinglish, on the phone"),
    "+919000000004": Actor("Algenib", "hearty and friendly Punjabi man, Hinglish, on the phone"),
    "+919000000005": Actor("Vindemiatrix", "calm older Gujarati woman, Hinglish, on the phone"),
    "+919000000099": Actor("Puck", "a little worried, casual Hinglish, on the phone"),
    None: Actor("Kore", "in a hurry but polite, natural Hinglish, on the phone"),
}


def recording(caller: str | None, line: ScriptLine) -> bytes | None:
    """The sound of this line. None if it was never recorded: then it is played silently."""
    file = _file(caller, line)
    if not file.exists():
        return None
    with wave.open(str(file)) as sound:
        words: bytes = sound.readframes(sound.getnframes())
    return words


def seconds(sound: bytes) -> float:
    return len(sound) / 2 / RATE


def like_a_phone(sound: bytes) -> bytes:
    """Gemini's 24,000 samples a second, turned into the 8,000 of a phone line.

    Every three samples become their average. Just dropping two of the three would hiss.
    """
    samples = array("h", sound[: len(sound) // 6 * 6])
    return array("h", (sum(samples[i : i + 3]) // 3 for i in range(0, len(samples), 3))).tobytes()


# ---------- Making the recordings ----------


async def record(key: str) -> None:
    """Record every call that has a line without a recording, and remove what nobody says now."""
    FOLDER.mkdir(exist_ok=True)
    wanted = {_file(caller, line) for caller, lines in SAMPLE_CALLS.items() for line in lines}
    for file in set(FOLDER.glob("*.wav")) - wanted:
        file.unlink()

    # The voices are only in the version of Google's service called v1beta.
    options = types.HttpOptions(api_version="v1beta", timeout=120_000)
    client = genai.Client(api_key=key, http_options=options).aio
    try:
        for caller, lines in SAMPLE_CALLS.items():
            if all(_file(caller, line).exists() for line in lines):
                continue
            pieces = await _record_call(client, caller, lines)
            for line, sound in zip(lines, pieces, strict=True):
                _save(_file(caller, line), sound)
                log.info("%.1f s: %s", seconds(sound), line.text)
            await asyncio.sleep(REST)
    finally:
        await client.aclose()


async def _record_call(
    client: genai.client.AsyncClient, caller: str | None, lines: list[ScriptLine]
) -> list[bytes]:
    """The whole call in one go, because then the two voices react to each other."""
    actors = {Speaker.SUPPORT: SUPPORT, Speaker.CUSTOMER: CUSTOMERS[caller]}
    parts = [
        types.Part(
            text=f"{line.text} <long pause>",  # that is where we cut
            speech_metadata=types.SpeechMetadata(
                speaker=line.speaker.value, style=actors[line.speaker].manner
            ),
        )
        for line in lines
    ]
    voices = [
        types.SpeakerVoiceConfig(
            speaker=speaker.value,
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=actor.voice)
            ),
        )
        for speaker, actor in actors.items()
    ]
    both = types.MultiSpeakerVoiceConfig(speaker_voice_configs=voices)
    config = types.GenerateContentConfig(
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(multi_speaker_voice_config=both),
    )
    for attempt in range(TRIES):
        model = MODELS[attempt % len(MODELS)]
        try:
            reply = await client.models.generate_content(
                model=model, contents=types.Content(role="user", parts=parts), config=config
            )
        except genai.errors.APIError as error:
            if error.code not in (429, 500, 502, 503, 504):
                raise
            log.warning("%s says %s, waiting", model, error.code)
        else:
            if pieces := cut(like_a_phone(_sound_in(reply)), [line.text for line in lines]):
                return pieces
            log.warning("the pauses don't fit the lines, trying again")
        await asyncio.sleep(REST)
    raise SystemExit("Gemini couldn't record this call. Run the command again later.")


def _sound_in(reply: types.GenerateContentResponse) -> bytes:
    content = reply.candidates[0].content if reply.candidates else None
    parts = content.parts if content and content.parts else []
    sound = b"".join(p.inline_data.data or b"" for p in parts if p.inline_data)
    # A WAV file starts with 44 bytes about itself. Without removing them you hear a click.
    return sound[44:] if sound.startswith(b"RIFF") else sound


def cut(sound: bytes, texts: list[str]) -> list[bytes] | None:
    """Cut a call into its lines, at the silences between them. None if no way to cut it fits.

    People also pause inside a line, so the longest silences aren't always the right ones. But a
    long text takes longer to say than a short one. So this looks for the silences that are long
    *and* give every line about the time that its text needs.
    """
    samples = array("h", sound)
    loud = [i for i, sample in enumerate(samples) if abs(sample) > QUIET]
    if not loud:
        return None
    # A silence lies between two loud samples that follow each other but are far apart.
    silences = [(a, b) for a, b in pairwise(loud) if b - a > SHORTEST_PAUSE * RATE]
    speaking = loud[-1] - loud[0] - sum(b - a for a, b in silences)
    per_letter = max(speaking, 1) / sum(map(len, texts))

    # For each silence: the best way to have said all lines so far by then, as (cost, cuts).
    ways: dict[tuple[int, int], tuple[float, list[tuple[int, int]]]] = {(0, loud[0]): (0, [])}
    for number, text in enumerate(texts, 1):
        ends = silences if number < len(texts) else [(loud[-1], loud[-1])]
        further = {}
        for end, start_of_next in ends:
            choices = [
                (
                    # 0 if the time is just right, and more the further off it is, either way.
                    cost
                    + abs(math.log((end - start) / (len(text) * per_letter)))
                    - (start_of_next - end) / RATE,  # a long silence is a good sign
                    [*cuts, (start, end)],
                )
                for (_, start), (cost, cuts) in ways.items()
                if start < end
            ]
            if choices:
                further[end, start_of_next] = min(choices)
        ways = further
    if not ways:
        return None
    _, lines = min(ways.values())

    margin = RATE // 20  # keep a twentieth of a second, or soft first letters get lost
    pieces = [samples[max(0, start - margin) : end + margin].tobytes() for start, end in lines]
    # Even the best way can be wrong. Then some line would be spoken impossibly fast or slowly.
    speeds = [len(text) / seconds(piece) for text, piece in zip(texts, pieces, strict=True)]
    return pieces if all(SLOWEST < speed < FASTEST for speed in speeds) else None


def _save(file: Path, sound: bytes) -> None:
    with wave.open(str(file), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(sound)


def _file(caller: str | None, line: ScriptLine) -> Path:
    """The name is a fingerprint of the caller, the voice and the words.

    So a recording can never belong to an older version of a line: change one letter, and the name
    no longer fits.
    """
    actor = SUPPORT if line.speaker is Speaker.SUPPORT else CUSTOMERS[caller]
    fingerprint = hashlib.sha256("|".join((str(caller), *actor, line.text)).encode()).hexdigest()
    return FOLDER / f"{fingerprint[:16]}.wav"
