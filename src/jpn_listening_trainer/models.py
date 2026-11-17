from pydantic import BaseModel
from typing import Dict, List, Optional

class Turn(BaseModel):
    speaker: str
    segments: List[str]
    segments: Optional[List[str]]

class Narration(BaseModel):
    voice_id: str
    context: str

class QAndA(BaseModel):
    type: Optional[str] = None
    question: str
    answer: str
    incorrect_answers: List[str]

class AudioEffects(BaseModel):
    background_noise_id: Optional[str] = None
    environment_id: Optional[str] = None

class Exercise(BaseModel):

    voices: Dict[str, str]
    dialog: List[Turn]
    narration: Narration
    qna: List[QAndA]
    audio_effects: Optional[AudioEffects] = None

    def composed_dialog(self) -> List[Dict[str, str]]:
        result = []
        for turn in self.dialog:
            t = {
                "voice_id": self.voices[turn.speaker],
                "text": ''.join(turn.segments)
            }
            result.append(t)

        return result
