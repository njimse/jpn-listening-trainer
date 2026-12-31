from pydantic import BaseModel
from typing import Dict, List, Optional, Tuple, Union

class Turn(BaseModel):
    speaker: str
    segments: List[str]
    normalized_segments: Optional[List[str]] = []
    audio_segments: Optional[List[str]] = []
    readings: List[str]
    # For each segment, the start and end (ms, in the segment's audio) of each mora of its reading.
    # None where that isn't known.
    mora_timings: Optional[List[Optional[List[Tuple[int, int]]]]] = None

class Narration(BaseModel):
    voice_id: str
    context: str

class QAndA(BaseModel):
    type: Optional[str] = None
    question: str
    answer: str
    support: List[Tuple[int, int, int, int]]
    incorrect_answers: List[str]

class AudioEffects(BaseModel):
    background_noise_id: Optional[str] = None
    # environment_id: Optional[str] = None

class VoiceSpecification(BaseModel):
    voice_id: str
    filter_preset_id: Optional[str] = None
    distance: Optional[float] = 0.0
    send_level: Optional[float] = 1.0

    def dump_effects(self):
        result = {
            "distance": self.distance,
            "send_level": self.send_level
        }
        if self.filter_preset_id is not None:
            result["filter_preset_id"] = self.filter_preset_id
        return result

class Exercise(BaseModel):

    voices: Dict[str, VoiceSpecification]
    dialog: List[Turn]
    narration: Narration
    qna: List[QAndA]
    audio_effects: Optional[AudioEffects] = None
    speed: Optional[float] = None

    def composed_dialog(self, effects: bool = False, join_segments: bool = True) -> List[Dict[str, str]]:
        result = []
        for turn in self.dialog:
            voice_spec = self.voices[turn.speaker]
            t = {
                "voice_id": voice_spec.voice_id,
                "text": ''.join(turn.segments) if join_segments else turn.segments
            }
            if effects:
                t["audio_effects"] = voice_spec.dump_effects()
                
            result.append(t)

        return result
